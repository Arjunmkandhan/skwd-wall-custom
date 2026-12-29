use std::io::Read;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, SyncSender, TryRecvError, sync_channel};

const WIDTH: u32 = 640;
const HEIGHT: u32 = 360;
const FRAME_BYTES: usize = (WIDTH * HEIGHT * 4) as usize;

// A single progressive stream keeps both pipes bounded. No merging, temporary
// files, playlists, or user-configured download/postprocessing hooks.
fn source(id: &str) -> Result<Command, String> {
    if id.len() != 11 || !id.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
    {
        return Err("Invalid YouTube video ID".into());
    }
    let mut cmd = Command::new("yt-dlp");
    cmd.args([
        "--ignore-config",
        "--no-playlist",
        "--quiet",
        "--no-warnings",
        "--no-cache-dir",
        "--no-resize-buffer",
        "--buffer-size",
        "32K",
        "--socket-timeout",
        "10",
        "--retries",
        "1",
        "-f",
        "bv[protocol=https][height<=360]/b[protocol=https][height<=360]/wv*[protocol=https]",
        "-o",
        "-",
        "--",
    ])
    .arg(format!("https://www.youtube.com/watch?v={id}"));
    Ok(cmd)
}

fn decoder() -> Command {
    let mut cmd = Command::new("ffmpeg");
    // Read at playback speed even when the network could deliver the whole
    // file immediately. Backpressure propagates through stdin to yt-dlp.
    let filter = format!(
        "fps=15,scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,\
         pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    );
    cmd.args(["-nostdin", "-loglevel", "error", "-re", "-threads", "2"])
        .args(["-protocol_whitelist", "pipe", "-probesize", "128k", "-analyzeduration", "500000"])
        .args(["-i", "pipe:0", "-an", "-sn", "-dn", "-vf", &filter])
        .args(["-pix_fmt", "rgba", "-threads", "1", "-f", "rawvideo", "pipe:1"]);
    cmd
}

struct Helper(Child);

impl Helper {
    fn start(cmd: &mut Command) -> Result<Self, String> {
        cmd.stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .map(Self)
            .map_err(|err| format!("{}: {err}", cmd.get_program().to_string_lossy()))
    }
}

impl Drop for Helper {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

pub(crate) struct YoutubePreview {
    source: Helper,
    decoder: Helper,
    frames: Receiver<Vec<u8>>,
}

pub(crate) enum Playback {
    Pending,
    Frame { width: u32, height: u32, rgba: Vec<u8> },
    End,
}

impl YoutubePreview {
    pub(crate) fn start(id: &str) -> Result<Self, String> {
        Self::spawn(source(id)?, decoder())
    }

    fn spawn(mut input: Command, mut decode: Command) -> Result<Self, String> {
        let mut source = Helper::start(input.stdin(Stdio::null()))?;
        let stream = source.0.stdout.take().expect("piped video stream");
        let mut decoder = Helper::start(decode.stdin(stream))?;
        let output = decoder.0.stdout.take().expect("piped raw frames");
        let (tx, frames) = sync_channel(1);
        std::thread::Builder::new()
            .name("youtube-preview".into())
            .spawn(move || read_frames(output, &tx))
            .map_err(|err| err.to_string())?;
        Ok(Self { source, decoder, frames })
    }

    pub(crate) fn poll(&mut self) -> Result<Playback, String> {
        match self.frames.try_recv() {
            Ok(rgba) => Ok(Playback::Frame { width: WIDTH, height: HEIGHT, rgba }),
            Err(TryRecvError::Empty) => Ok(Playback::Pending),
            Err(TryRecvError::Disconnected) => {
                for (tool, child) in [("ffmpeg", &mut self.decoder), ("yt-dlp", &mut self.source)] {
                    let Some(status) = child.0.try_wait().map_err(|err| err.to_string())? else {
                        return Ok(Playback::Pending);
                    };
                    if !status.success() {
                        return Err(format!("YouTube preview failed ({tool})"));
                    }
                }
                Ok(Playback::End)
            }
        }
    }
}

fn read_frames(mut output: impl Read, tx: &SyncSender<Vec<u8>>) {
    loop {
        let mut frame = vec![0; FRAME_BYTES];
        if output.read_exact(&mut frame).is_err() || tx.send(frame).is_err() {
            return;
        }
    }
}

#[cfg(test)]
mod tests;

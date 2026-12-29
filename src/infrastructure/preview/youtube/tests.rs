use super::*;
use std::time::Duration;

#[test]
fn only_streams_a_single_youtube_video_to_stdout() {
    let cmd = source("Abc-_123456").unwrap();
    let args: Vec<_> = cmd.get_args().map(|arg| arg.to_str().unwrap()).collect();
    assert!(args.contains(&"--no-playlist"));
    assert!(args.contains(&"--ignore-config"));
    assert!(args.windows(2).any(|pair| pair == ["-o", "-"]));
    assert_eq!(args.last(), Some(&"https://www.youtube.com/watch?v=Abc-_123456"));
    assert!(source("ab&list=123").is_err());
    assert!(source("").is_err());
    assert!(decoder().get_args().any(|arg| arg == "-re"));
}

#[test]
fn partial_frame_is_never_displayed() {
    let (tx, rx) = sync_channel(1);
    let data = vec![7; FRAME_BYTES + 9];
    read_frames(data.as_slice(), &tx);
    assert_eq!(rx.try_recv().unwrap(), &data[..FRAME_BYTES]);
    assert!(matches!(rx.try_recv(), Err(TryRecvError::Empty)));
}

#[test]
fn streams_before_input_finishes_and_reaps_both_helpers_on_close() {
    // A limitless source makes any attempt to wait for completion fail.
    let mut input = Command::new("cat");
    input.arg("/dev/zero");
    let mut preview = YoutubePreview::spawn(input, Command::new("cat")).unwrap();
    for _ in 0..2 {
        let frame = preview.frames.recv_timeout(Duration::from_secs(5)).unwrap();
        assert_eq!(frame.len(), FRAME_BYTES);
    }
    assert!(preview.source.0.try_wait().unwrap().is_none());
    let pids = [preview.source.0.id(), preview.decoder.0.id()];
    drop(preview);
    for pid in pids {
        assert!(!std::path::Path::new(&format!("/proc/{pid}")).exists());
    }
}

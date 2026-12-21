// Also compiled into the custom daemon by install-custom.sh.
pub const START_FROM: &str = "sources.youtube.startFrom";

pub fn parse_clock(raw: &str) -> Option<u64> {
    let mut total = 0_u64;
    for (index, part) in raw.trim().split(':').enumerate() {
        if index >= 3 || !part.bytes().all(|ch| ch.is_ascii_digit()) {
            return None;
        }
        let value = part.parse::<u64>().ok()?;
        if index > 0 && value >= 60 {
            return None;
        }
        total = total.checked_mul(60)?.checked_add(value)?;
    }
    i64::try_from(total).is_ok().then_some(total)
}

pub fn minutes_to_seconds(minutes: f64) -> Option<u64> {
    if !minutes.is_finite() || minutes < 0.0 {
        return None;
    }
    if minutes == 0.0 {
        return Some(0);
    }
    // Zero is reserved for “through the end”, even for sub-second inputs.
    Some((minutes.min(600.0) * 60.0).round().max(1.0) as u64)
}

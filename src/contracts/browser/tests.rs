use super::clip_time::{minutes_to_seconds, parse_clock};
use super::*;

#[test]
fn source_registry_round_trip() {
    let expected = [
        ("wallhaven", "Wallhaven", true, ApplyKind::Static),
        ("steam", "Steam Workshop", true, ApplyKind::WallpaperEngine),
        ("unsplash", "Unsplash", true, ApplyKind::Static),
        ("pexels", "Pexels", true, ApplyKind::Static),
        ("youtube", "YouTube", true, ApplyKind::Video),
        ("bing", "Bing Daily", false, ApplyKind::Static),
    ];
    assert_eq!(Source::ALL.len(), expected.len());
    for (source, (key, label, searchable, kind)) in Source::ALL.into_iter().zip(expected) {
        assert_eq!(source.key(), key);
        assert_eq!(source.label(), label);
        assert_eq!(source.searchable(), searchable);
        assert_eq!(source.apply_kind(), kind);
        assert_eq!(Source::from_key(key), Some(source));
    }
    assert_eq!(Source::from_key("unknown"), None);
}

#[test]
fn youtube_fractional_minutes() {
    assert_eq!(minutes_to_seconds(0.5), Some(30));
    assert_eq!(minutes_to_seconds(2.5), Some(150));
    assert_eq!(minutes_to_seconds(0.001), Some(1));
    assert_eq!(minutes_to_seconds(0.0), Some(0));
    assert_eq!(minutes_to_seconds(0.33), Some(20));
    assert_eq!(minutes_to_seconds(-1.0), None);
    assert_eq!(minutes_to_seconds(f64::NAN), None);
}

#[test]
fn youtube_start_from() {
    for clock in ["0:0:30", "00:30", "30"] {
        assert_eq!(parse_clock(clock), Some(30));
    }
    assert_eq!(parse_clock("1:02:03"), Some(3723));
    for clock in ["1:60", "10:65:30", "1:2:3:4", "-1", "0::1", "18446744073709551615:00"] {
        assert_eq!(parse_clock(clock), None);
    }
}

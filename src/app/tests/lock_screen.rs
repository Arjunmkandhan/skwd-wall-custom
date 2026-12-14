use super::*;
use iced::keyboard::{Key, Modifiers, key::Named};
use skwd_config::keys::plasma::{LOCK_SCREEN_IMAGE, LOCK_SCREEN_MODE};

fn picker() -> App {
    let mut app = test_app();
    let walls = ["sea #1.png", "night 月.png"].map(|name| {
        let path = app.config.config_path.with_file_name(name);
        std::fs::write(&path, []).unwrap();
        let mut row = static_wall(name, 1);
        row["path"] = json!(path);
        row
    });
    seed(&mut app, &walls);
    app.library_session.filtered = vec![1, 0];
    app.scene.set_current(0, 2);
    app
}

fn enter(app: &mut App, modifiers: Modifiers) {
    let key = Key::Named(Named::Enter);
    let _ = update(app, Message::KeyPressed(key.clone(), modifiers));
    let _ = update(app, Message::KeyReleased(key));
}

fn pending(app: &App) -> u64 {
    *app.daemon
        .pending
        .iter()
        .find(|(_, request)| matches!(request, Pending::PickerLockScreen { .. }))
        .unwrap()
        .0
}

fn confirm(app: &mut App) {
    let id = pending(app);
    respond(app, id, json!({"ok": true, "target": "plasma", "enabled": true}));
}

#[test]
fn lock_only_then_plain_enter_keeps_the_lock_image() {
    let mut app = picker();
    let path = app.library_session.library.catalog().items[1].path.clone();
    enter(&mut app, Modifiers::LOGO | Modifiers::SHIFT);
    let calls = drain_calls(&app);
    assert!(calls.iter().any(|(method, params)| method == wall_proto::rpc::LOCKSCREEN_SET
        && *params == json!({"target":"plasma","enabled":true})));
    assert!(!calls.iter().any(|(method, _)| method == "wall.apply"));
    let saved: Value =
        serde_json::from_slice(&std::fs::read(&app.config.config_path).unwrap()).unwrap();
    assert_eq!(saved["plasma"]["lockScreen"]["mode"], "static");
    assert_eq!(saved["plasma"]["lockScreen"]["image"], path);
    confirm(&mut app);
    assert!(app.daemon.last_wallpaper.is_none());
    app.scene.set_current(1, 2);
    enter(&mut app, Modifiers::NONE);
    assert_eq!(
        app.daemon.last_wallpaper.as_ref().unwrap()["path"],
        app.library_session.library.catalog().items[0].path
    );
    assert_eq!(app.config.str_path(LOCK_SCREEN_IMAGE), path);
    assert!(!drain_calls(&app).iter().any(|(method, _)| method == wall_proto::rpc::LOCKSCREEN_SET));
}

#[test]
fn both_waits_for_confirmation_and_uses_original_card_once() {
    let mut app = picker();
    let chord = Message::KeyPressed(Key::Named(Named::Enter), Modifiers::LOGO | Modifiers::CTRL);
    let _ = update(&mut app, chord.clone());
    let path = app.config.str_path(LOCK_SCREEN_IMAGE);
    assert!(app.daemon.last_wallpaper.is_none());
    app.scene.set_current(1, 2);
    confirm(&mut app);
    let _ = update(&mut app, chord);
    let calls = drain_calls(&app);
    assert_eq!(
        calls.iter().filter(|(method, _)| method == wall_proto::rpc::LOCKSCREEN_SET).count(),
        1
    );
    assert_eq!(calls.iter().filter(|(method, _)| method == "wall.apply").count(), 1);
    assert_eq!(app.daemon.last_wallpaper.unwrap()["path"], path);
}

#[test]
fn rejected_lock_restores_settings_without_applying_desktop() {
    let mut app = picker();
    app.config.set_key(LOCK_SCREEN_MODE, json!("follow"));
    app.config.save_key(LOCK_SCREEN_IMAGE, json!("/old.png"));
    enter(&mut app, Modifiers::LOGO | Modifiers::CTRL);
    app.config.save_key("general.closeOnSelection", json!(true));
    let id = pending(&app);
    reject(&mut app, id, "plugin unavailable");
    assert_eq!(app.config.str_path(LOCK_SCREEN_MODE), "follow");
    assert_eq!(app.config.str_path(LOCK_SCREEN_IMAGE), "/old.png");
    assert!(app.config.close_on_selection());
    assert!(app.daemon.last_wallpaper.is_none());
    assert!(app.runtime_state.toast.unwrap().0.contains("plugin unavailable"));
}

#[test]
fn no_lock_changes_in_panels_or_with_extra_modifiers() {
    let mut app = picker();
    enter(&mut app, Modifiers::LOGO | Modifiers::CTRL | Modifiers::SHIFT);
    let _ = update(&mut app, Message::OpenPlaylists);
    enter(&mut app, Modifiers::LOGO | Modifiers::SHIFT);
    assert!(app.config.str_path(LOCK_SCREEN_IMAGE).is_empty());
    assert!(app.daemon.last_wallpaper.is_none());
    assert!(!drain_calls(&app).iter().any(|(method, _)| method == wall_proto::rpc::LOCKSCREEN_SET));
}

#[test]
fn dynamic_wallpapers_require_a_still() {
    for kind in [WallpaperKind::We, WallpaperKind::Video] {
        let mut app = picker();
        edit_catalog(&mut app, |catalog| catalog.items[1].kind = kind);
        enter(&mut app, Modifiers::LOGO | Modifiers::CTRL);
        assert!(app.daemon.pending.is_empty());
        assert!(app.daemon.last_wallpaper.is_none());
        let still = app.library_session.library.catalog().items[0].path.clone();
        edit_catalog(&mut app, |catalog| catalog.items[1].thumb.clone_from(&still));
        enter(&mut app, Modifiers::LOGO | Modifiers::SHIFT);
        assert_eq!(app.config.str_path(LOCK_SCREEN_IMAGE), still);
    }
}

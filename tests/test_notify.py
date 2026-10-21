from screen_markup import notify


def test_clicking_the_notice_opens_the_screenshot_with_terminal_notifier_from_the_path(tmp_path, monkeypatch):
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "terminal-notifier").write_text('#!/bin/sh\nwhile [ "$1" != -execute ]; do shift; done\nsh -c "$2"\n')
    (tools / "open").write_text(f'#!/bin/sh\nprintf %s "$1" > {tmp_path}/opened\n')
    for tool in tools.iterdir():
        tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:/usr/bin:/bin")
    screenshot = tmp_path / "it's a shot.png"

    notify.send("marked up", open_path=screenshot)

    assert (tmp_path / "opened").read_text() == str(screenshot)

from player.minimize_pause import MinimizePause


def test_minimize_while_playing_pauses_and_restore_resumes():
    mp = MinimizePause()
    assert mp.on_minimized(is_playing=True, is_walking=False) == (True, False)
    assert mp.on_restored(is_playing=False) == (True, False)


def test_minimize_while_paused_does_nothing_on_restore():
    mp = MinimizePause()
    assert mp.on_minimized(is_playing=False, is_walking=False) == (False, False)
    assert mp.on_restored(is_playing=False) == (False, False)


def test_frame_walk_is_suspended_and_resumed():
    mp = MinimizePause()
    assert mp.on_minimized(is_playing=False, is_walking=True) == (False, True)
    assert mp.on_restored(is_playing=False) == (False, True)


def test_restore_without_minimize_is_noop():
    mp = MinimizePause()
    assert mp.on_restored(is_playing=False) == (False, False)


def test_restore_does_not_resume_twice():
    mp = MinimizePause()
    mp.on_minimized(is_playing=True, is_walking=True)
    mp.on_restored(is_playing=False)
    assert mp.on_restored(is_playing=False) == (False, False)


def test_restore_skips_play_if_already_playing():
    mp = MinimizePause()
    mp.on_minimized(is_playing=True, is_walking=False)
    assert mp.on_restored(is_playing=True) == (False, False)


def test_reset_forgets_pending_resume():
    mp = MinimizePause()
    mp.on_minimized(is_playing=True, is_walking=True)
    mp.reset()
    assert mp.on_restored(is_playing=False) == (False, False)


def test_repeated_minimize_keeps_original_intent():
    # A second minimize event (e.g. duplicate WindowStateChange) arrives after
    # we already paused — it must not overwrite the "was playing" memory.
    mp = MinimizePause()
    mp.on_minimized(is_playing=True, is_walking=False)
    mp.on_minimized(is_playing=False, is_walking=False)
    assert mp.on_restored(is_playing=False) == (True, False)

import sys
from datetime import timedelta
from PyQt6.QtCore import QObject, pyqtSignal


class MediaController(QObject):
    """Cross-platform native OS media controls (Windows SMTC & macOS Now Playing)."""

    play_requested = pyqtSignal()
    pause_requested = pyqtSignal()
    toggle_requested = pyqtSignal()
    next_requested = pyqtSignal()
    prev_requested = pyqtSignal()
    seek_requested = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._backend = None

        if sys.platform == "win32":
            self._backend = self._init_windows()
        elif sys.platform == "darwin":
            self._backend = self._init_macos()

    # ------------------------------------------------------------------
    # Windows 10/11: System Media Transport Controls (SMTC)
    # ------------------------------------------------------------------
    def _init_windows(self):
        try:
            from winrt.windows.media import (
                MediaPlaybackStatus,
                MediaPlaybackType,
                SystemMediaTransportControlsButton,
                SystemMediaTransportControlsTimelineProperties,
            )
            from winrt.windows.media.playback import MediaPlayer
            from winrt.windows.storage.streams import (
                DataWriter,
                InMemoryRandomAccessStream,
                RandomAccessStreamReference,
            )
        except Exception as e:
            print(f"[MediaController] Windows SMTC init failed: {e}")
            return None

        player = MediaPlayer()
        player.command_manager.is_enabled = False
        smtc = player.system_media_transport_controls
        smtc.is_enabled = True
        smtc.is_play_enabled = True
        smtc.is_pause_enabled = True
        smtc.is_next_enabled = True
        smtc.is_previous_enabled = True

        def on_button_pressed(_sender, args):
            btn = args.button
            if btn == SystemMediaTransportControlsButton.PLAY:
                self.play_requested.emit()
            elif btn == SystemMediaTransportControlsButton.PAUSE:
                self.pause_requested.emit()
            elif btn == SystemMediaTransportControlsButton.NEXT:
                self.next_requested.emit()
            elif btn == SystemMediaTransportControlsButton.PREVIOUS:
                self.prev_requested.emit()

        def on_position_change(_sender, args):
            pos = args.requested_playback_position
            sec = pos.total_seconds() if isinstance(pos, timedelta) else float(pos) / 1e7
            self.seek_requested.emit(max(0.0, sec))

        btn_token = smtc.add_button_pressed(on_button_pressed)
        pos_token = smtc.add_playback_position_change_requested(on_position_change)

        return {
            "platform": "win32",
            "player": player,
            "smtc": smtc,
            "btn_token": btn_token,
            "pos_token": pos_token,
            "MediaPlaybackStatus": MediaPlaybackStatus,
            "MediaPlaybackType": MediaPlaybackType,
            "TimelineProps": SystemMediaTransportControlsTimelineProperties,
            "DataWriter": DataWriter,
            "InMemoryRandomAccessStream": InMemoryRandomAccessStream,
            "RandomAccessStreamReference": RandomAccessStreamReference,
        }

    # ------------------------------------------------------------------
    # macOS: MPRemoteCommandCenter & MPNowPlayingInfoCenter
    # ------------------------------------------------------------------
    def _init_macos(self):
        try:
            import MediaPlayer as MP
            from AppKit import NSImage
            from Foundation import NSData
        except ImportError:
            return None

        cmd_center = MP.MPRemoteCommandCenter.sharedCommandCenter()
        info_center = MP.MPNowPlayingInfoCenter.defaultCenter()

        def _make_handler(sig):
            def handler(_event):
                sig.emit()
                return MP.MPRemoteCommandHandlerStatusSuccess
            return handler

        def _seek_handler(event):
            self.seek_requested.emit(float(event.positionTime()))
            return MP.MPRemoteCommandHandlerStatusSuccess

        targets = []
        for cmd, sig in [
            (cmd_center.playCommand(), self.play_requested),
            (cmd_center.pauseCommand(), self.pause_requested),
            (cmd_center.togglePlayPauseCommand(), self.toggle_requested),
            (cmd_center.nextTrackCommand(), self.next_requested),
            (cmd_center.previousTrackCommand(), self.prev_requested),
        ]:
            cmd.setEnabled_(True)
            targets.append((cmd, cmd.addTargetWithHandler_(_make_handler(sig))))

        pos_cmd = cmd_center.changePlaybackPositionCommand()
        pos_cmd.setEnabled_(True)
        targets.append((pos_cmd, pos_cmd.addTargetWithHandler_(_seek_handler)))

        return {
            "platform": "darwin",
            "MP": MP,
            "NSImage": NSImage,
            "NSData": NSData,
            "info_center": info_center,
            "targets": targets,
            "now_playing": {},
        }

    # ------------------------------------------------------------------
    # Public API called by SpectrumPlayer
    # ------------------------------------------------------------------
    def update_metadata(self, title: str, artist: str, duration: float, art_bytes: bytes | None = None):
        if not self._backend:
            return

        if self._backend["platform"] == "win32":
            smtc = self._backend["smtc"]
            updater = smtc.display_updater
            updater.type = self._backend["MediaPlaybackType"].MUSIC
            updater.music_properties.title = title or "Unknown title"
            updater.music_properties.artist = artist or "Unknown artist"

            if art_bytes:
                try:
                    import time
                    stream = self._backend["InMemoryRandomAccessStream"]()
                    writer = self._backend["DataWriter"](stream)
                    writer.write_bytes(art_bytes)
                    op = writer.store_async()
                    while op.status == 0:  # AsyncStatus.STARTED
                        time.sleep(0.002)
                    writer.detach_stream()
                    stream.seek(0)
                    updater.thumbnail = self._backend["RandomAccessStreamReference"].create_from_stream(stream)
                except Exception as e:
                    print(f"[MediaController] Thumbnail error: {e}")
                    updater.thumbnail = None
            else:
                updater.thumbnail = None

            updater.update()
            self.update_timeline(0.0, duration)

        elif self._backend["platform"] == "darwin":
            MP = self._backend["MP"]
            info = dict(self._backend["now_playing"])
            info[MP.MPMediaItemPropertyTitle] = title or "Unknown title"
            info[MP.MPMediaItemPropertyArtist] = artist or "Unknown artist"
            info[MP.MPMediaItemPropertyPlaybackDuration] = float(duration)
            info[MP.MPNowPlayingInfoPropertyElapsedPlaybackTime] = 0.0

            if art_bytes:
                try:
                    ns_data = self._backend["NSData"].dataWithBytes_length_(art_bytes, len(art_bytes))
                    ns_img = self._backend["NSImage"].alloc().initWithData_(ns_data)
                    if ns_img:
                        artwork = MP.MPMediaItemArtwork.alloc().initWithBoundsSize_requestHandler_(
                            ns_img.size(), lambda _size: ns_img
                        )
                        info[MP.MPMediaItemPropertyArtwork] = artwork
                except Exception:
                    info.pop(MP.MPMediaItemPropertyArtwork, None)
            else:
                info.pop(MP.MPMediaItemPropertyArtwork, None)

            self._backend["now_playing"] = info
            self._backend["info_center"].setNowPlayingInfo_(info)

    def update_playback_state(self, is_playing: bool, position: float, duration: float):
        if not self._backend:
            return

        if self._backend["platform"] == "win32":
            Status = self._backend["MediaPlaybackStatus"]
            self._backend["smtc"].playback_status = Status.PLAYING if is_playing else Status.PAUSED
            self.update_timeline(position, duration)

        elif self._backend["platform"] == "darwin":
            MP = self._backend["MP"]
            info = dict(self._backend["now_playing"])
            info[MP.MPNowPlayingInfoPropertyPlaybackRate] = 1.0 if is_playing else 0.0
            info[MP.MPNowPlayingInfoPropertyElapsedPlaybackTime] = float(position)
            info[MP.MPMediaItemPropertyPlaybackDuration] = float(duration)
            self._backend["now_playing"] = info
            self._backend["info_center"].setNowPlayingInfo_(info)
            self._backend["info_center"].setPlaybackState_(
                MP.MPNowPlayingPlaybackStatePlaying if is_playing else MP.MPNowPlayingPlaybackStatePaused
            )

    def update_timeline(self, position: float, duration: float):
        if not self._backend or duration <= 0:
            return

        if self._backend["platform"] == "win32":
            props = self._backend["TimelineProps"]()
            props.start_time = timedelta(seconds=0)
            props.min_seek_time = timedelta(seconds=0)
            props.end_time = timedelta(seconds=duration)
            props.max_seek_time = timedelta(seconds=duration)
            props.position = timedelta(seconds=max(0.0, min(position, duration)))
            self._backend["smtc"].update_timeline_properties(props)

    def shutdown(self):
        if not self._backend:
            return
        if self._backend["platform"] == "win32":
            smtc = self._backend["smtc"]
            smtc.remove_button_pressed(self._backend["btn_token"])
            smtc.remove_playback_position_change_requested(self._backend["pos_token"])
            smtc.is_enabled = False
        elif self._backend["platform"] == "darwin":
            for cmd, target in self._backend["targets"]:
                cmd.removeTarget_(target)
            self._backend["info_center"].setNowPlayingInfo_(None)
import os
import tempfile
import unittest
from pathlib import Path

from kit_py import __version__
from kit_py.audio_mixer import VirtualMicRouterEngine, load_mixer_presets
from kit_py.cli import build_parser, main as cli_main
from kit_py.defense_tools import (
    audit_startup_persistence,
    inspect_network_connections,
    quarantine_file,
    restore_quarantined_file,
)
from kit_py.dev_tools import get_lan_ip, list_listening_ports
from kit_py.gamer_tools import calculate_target_bitrates, run_game_boost
from kit_py.web_ui import HTML_TEMPLATE, SESSION_TOKEN, is_authorized_request


class TestKitV3MegaRelease(unittest.TestCase):
    def test_version_and_cli_commands_registered(self):
        self.assertEqual(__version__, "3.0.0")
        parser = build_parser()
        for cmd in [
            ["help"],
            ["mixer", "-l", "150", "-r", "80", "-m", "200"],
            ["guard", "--list-vault"],
            ["net", "--json"],
            ["startup", "--json"],
            ["boost", "--restore"],
            ["compress", "clip.mp4", "--size", "9.5"],
            ["rec", "-d", "10", "--gif"],
            ["ping", "1.1.1.1", "-c", "3"],
            ["share", "-p", "8090"],
            ["ports", "--json"],
            ["launcher"],
            ["update", "--check"],
        ]:
            args = parser.parse_args(cmd)
            self.assertEqual(args.command, cmd[0])

    def test_audio_matrix_pro_dsp_gate_limiter_and_stereo_ears(self):
        import numpy as np

        eng = VirtualMicRouterEngine()
        eng.gate_db = -35.0
        eng.mic_gain_pct = 500.0
        eng.left_ear_pct = 200.0
        eng.right_ear_pct = 50.0
        eng.soft_limiter = True
        eng.bass_db = 4.0
        eng.treble_db = 2.0

        # 1. Near-silent noise should be attenuated by Noise Gate
        quiet = np.full(512, 0.0005, dtype=np.float32)
        out_q = eng.process_dsp_block(quiet)
        self.assertEqual(out_q.shape, (512, 2))
        self.assertFalse(eng.gate_open)

        # 2. Loud voice signal should open gate, stay bounded in [-1, 1] via soft limiter,
        #    and Left Ear must be noticeably louder than Right Ear
        t = np.linspace(0, 0.01, 512, dtype=np.float32)
        voice = 0.25 * np.sin(2.0 * np.pi * 440.0 * t)
        for _ in range(4):
            out_v = eng.process_dsp_block(voice)
        self.assertTrue(eng.gate_open)
        self.assertLessEqual(float(np.max(np.abs(out_v))), 1.0)
        self.assertGreater(float(np.mean(np.abs(out_v[:, 0]))), float(np.mean(np.abs(out_v[:, 1]))))

        # 3. Default presets exist
        presets = load_mixer_presets()
        self.assertIn("Clean Voice", presets)
        self.assertIn("600% Overdrive", presets)

    def test_quarantine_vault_roundtrip_and_neutralization(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "fake_threat.bin"
            original_payload = b"MZ\x90\x00SUPER_SECRET_BINARY_PAYLOAD_12345"
            sample.write_bytes(original_payload)

            entry = quarantine_file(sample, reason="Unit Test Quarantine")
            self.assertFalse(sample.exists())
            vault_bytes = Path(entry["vault_file"]).read_bytes()
            self.assertTrue(vault_bytes.startswith(b"KITQ3\x00"))
            self.assertNotIn(b"SUPER_SECRET_BINARY_PAYLOAD", vault_bytes)

            restored = restore_quarantined_file(entry["id"])
            self.assertEqual(restored, sample.resolve())
            self.assertEqual(restored.read_bytes(), original_payload)

    def test_defense_net_and_startup_audit(self):
        net_res = inspect_network_connections(as_json=True)
        self.assertIn("connections", net_res)
        st_res = audit_startup_persistence(as_json=True)
        self.assertIn("entries", st_res)

    def test_gamer_discord_bitrate_and_boost(self):
        rates_short = calculate_target_bitrates(duration_secs=30.0, target_mb=9.5)
        rates_long = calculate_target_bitrates(duration_secs=300.0, target_mb=9.5)
        self.assertGreater(rates_short["video_kbps"], rates_long["video_kbps"])
        self.assertGreaterEqual(rates_long["video_kbps"], 120)

        res_b = run_game_boost(restore=False)
        self.assertEqual(res_b["mode"], "boosted")
        res_r = run_game_boost(restore=True)
        self.assertEqual(res_r["mode"], "restored")

    def test_dev_tools_lan_ip_and_ports(self):
        ip = get_lan_ip()
        self.assertTrue(len(ip.split(".")) == 4)
        p_res = list_listening_ports(as_json=True)
        self.assertIn("ports", p_res)

    def test_web_ui_v3_security_and_endpoints(self):
        self.assertIn("KIT // STUDIO", HTML_TEMPLATE)
        self.assertIn("v3.0", HTML_TEMPLATE)
        self.assertIn("/api/net", HTML_TEMPLATE)
        self.assertIn("/api/startup", HTML_TEMPLATE)
        self.assertIn("/api/boost", HTML_TEMPLATE)
        self.assertIn("/api/compress", HTML_TEMPLATE)
        self.assertIn("/api/ports", HTML_TEMPLATE)

        ok, _ = is_authorized_request({"Host": "127.0.0.1:8420", "X-Kit-Token": SESSION_TOKEN}, 8420)
        self.assertTrue(ok)
        ok_bad, _ = is_authorized_request({"Host": "evil.com:8420", "X-Kit-Token": SESSION_TOKEN}, 8420)
        self.assertFalse(ok_bad)


if __name__ == "__main__":
    unittest.main()

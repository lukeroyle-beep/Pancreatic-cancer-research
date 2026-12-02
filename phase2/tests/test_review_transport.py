"""Protocol tests use a tiny local fake server, never Codex or a model API."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from pdac import review_transport as transport


# A real pipe lifecycle makes deadline/EOF/cleanup tests exercise the adapter's
# nonblocking I/O rather than merely repeat its implementation with mock reads.
FAKE_SERVER = r'''
import json, sys, time
mode = sys.argv[1]
requests = []
def send(message):
    print(json.dumps(message), flush=True)
def notification(method, params):
    send({"method": method, "params": params})
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    requests.append(message)
    method = message["method"]
    if method == "initialize":
        result = {"userAgent": "local-test-double"}
    elif method == "account/read":
        result = {"account": {"type": "apiKey" if mode == "api_key" else "chatgpt"}}
    elif method == "thread/start":
        result = {
            "model": "replacement" if mode == "fallback" else "gpt-6.2-sol",
            "modelProvider": "openai", "serviceTier": "standard",
            "reasoningEffort": "medium", "instructionSources": [],
            "thread": {"id": "thread-test", "ephemeral": True}}
        if mode == "instructions":
            result["instructionSources"] = ["/unwanted/AGENTS.md"]
        notification("thread/started", {"thread": result["thread"]})
    elif method == "turn/start":
        result = {"turn": {"id": "turn-test", "status": "inProgress", "items": []}}
        if mode == "initial_tool":
            result["turn"]["items"] = [{"id": "tool", "type": "commandExecution"}]
        if mode == "initial_failed":
            result["turn"]["status"] = "failed"
    else:
        raise AssertionError("unexpected client request")
    if mode == "rpc_error" and method == "thread/start":
        send({"id": message["id"], "error": {"message": "test failure"}})
        continue
    send({"id": message["id"], "result": result})
    if method != "turn/start":
        continue
    if mode == "timeout":
        time.sleep(10)
        continue
    if mode == "eof":
        sys.exit(0)
    if mode == "tool_request":
        send({"id": "server-request", "method": "item/commandExecution/requestApproval", "params": {}})
        continue
    if mode == "tool_notification":
        notification("item/started", {"threadId": "thread-test", "turnId": "turn-test",
                                     "item": {"id": "tool", "type": "mcpToolCall"}})
        continue
    if mode == "unknown_notification":
        notification("future/tool", {})
        continue
    text = json.dumps({"proposal_only": True, "requests": requests})
    if mode == "duplicate_json": text = '{"a":1,"a":2}'
    if mode == "nonfinite": text = '{"a":NaN}'
    if mode == "overflow_number": text = '{"a":1e999}'
    if mode == "oversized": text = json.dumps({"a":"x" * 40000})
    if mode == "invalid_json": text = 'not json'
    item = {"id": "answer", "type": "agentMessage", "phase": "final_answer", "text": text}
    params = {"threadId": "thread-test", "turnId": "wrong" if mode == "wrong_turn" else "turn-test", "item": item}
    if mode == "missing_identity":
        del params["threadId"]
    notification("item/completed", params)
    if mode == "conflict":
        item = {**item, "text": '{"different":true}'}
    completed_items = [item]
    if mode == "two_answers":
        completed_items.append({**item, "id": "second"})
    if mode == "late_tool":
        completed_items.append({"type": "commandExecution", "id": "tool"})
    notification("turn/completed", {"threadId": "thread-test", "turn": {
        "id": "turn-test", "status": "failed" if mode == "failed" else "completed",
        "items": completed_items}})
'''


class ReviewTransportTests(unittest.TestCase):
    def server(self, mode="success"):
        process = subprocess.Popen([sys.executable, "-u", "-c", FAKE_SERVER, mode],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, start_new_session=True)

        def cleanup():
            if process.poll() is None:
                process.kill()
            process.wait(timeout=2)
            process.stdin.close()
            process.stdout.close()
        self.addCleanup(cleanup)
        return process

    def run_fake(self, mode="success", **kwargs):
        process = self.server(mode)
        result = transport._run_protocol(process, {"sources": []}, {"type": "object"},
                                         cwd=Path("/private/tmp"), **kwargs)
        self.assertIsNotNone(process.poll())
        self.assertTrue(process.stdin.closed)
        self.assertTrue(process.stdout.closed)
        return json.loads(result)

    def test_production_gate_has_no_attestation_or_environment_bypass(self):
        with patch.dict(os.environ, {"PDAC_REVIEW_ENABLED": "1", "RESERVE_PROTECTED": "true",
                                    "OPENAI_API_KEY": "must-not-be-used"}):
            admission = transport.production_admission()
            self.assertEqual(admission["status"], "blocked_capabilities")
            self.assertEqual((admission["model"], admission["effort"], admission["tier"]),
                             ("gpt-6.2-sol", "medium", "standard"))
            self.assertIn("shared_subscription_reserve_unprotected", admission["reasons"])
            with patch.object(transport.subprocess, "Popen") as process:
                with patch.object(transport.tempfile, "TemporaryDirectory") as temporary:
                    with self.assertRaises(transport.ReviewTransportBlocked) as error:
                        transport.propose({"enabled": True, "reserve_protected": True}, {})
                    self.assertEqual(error.exception.admission, admission)
                    process.assert_not_called()
                    temporary.assert_not_called()

    def test_one_structured_subscription_turn_has_exact_requested_controls(self):
        result = self.run_fake()
        requests = result["requests"]
        self.assertTrue(result["proposal_only"])
        self.assertEqual([x["method"] for x in requests],
                         ["initialize", "account/read", "thread/start", "turn/start"])
        self.assertEqual(requests[1]["params"], {"refreshToken": False})
        thread, turn = requests[2]["params"], requests[3]["params"]
        self.assertFalse(thread["allowProviderModelFallback"])
        self.assertTrue(thread["ephemeral"])
        self.assertEqual(thread["dynamicTools"], [])
        self.assertEqual(thread["environments"], [])
        self.assertEqual(turn["environments"], [])
        self.assertEqual(turn["additionalContext"], {})
        self.assertEqual((turn["model"], turn["effort"], turn["serviceTier"]),
                         ("gpt-6.2-sol", "medium", "standard"))
        self.assertEqual(turn["outputSchema"], {"type": "object"})
        self.assertEqual(turn["sandboxPolicy"], {"type": "readOnly", "networkAccess": False})
        self.assertEqual(turn["approvalPolicy"], "never")
        self.assertEqual(json.loads(turn["input"][0]["text"]), {"sources": []})

    def test_timeout_terminates_process_and_never_returns_partial_proposal(self):
        process = self.server("timeout")
        with self.assertRaises(TimeoutError):
            transport._run_protocol(process, {}, {}, cwd=Path("/private/tmp"), timeout=0.3)
        self.assertIsNotNone(process.poll())
        self.assertTrue(process.stdin.closed)
        self.assertTrue(process.stdout.closed)

    def test_failed_or_untrusted_server_transcripts_fail_closed(self):
        cases = {
            "api_key": "subscription_unverified", "fallback": "thread_settings_unverified",
            "instructions": "thread_settings_unverified", "rpc_error": "rpc_request_failed",
            "tool_request": "unexpected_server_request", "tool_notification": "unexpected_tool_or_item",
            "late_tool": "unexpected_tool_or_item", "initial_tool": "unexpected_tool_or_item",
            "initial_failed": "turn_failed", "unknown_notification": "unexpected_notification",
            "wrong_turn": "notification_identity_mismatch", "failed": "turn_failed",
            "missing_identity": "notification_identity_mismatch",
            "two_answers": "final_message_missing_or_ambiguous", "conflict": "conflicting_final_message",
            "duplicate_json": "invalid_json", "nonfinite": "invalid_json", "overflow_number": "invalid_json",
            "invalid_json": "invalid_json", "oversized": "output_size_exceeded",
            "eof": "server_output_closed",
        }
        for mode, code in cases.items():
            with self.subTest(mode=mode), self.assertRaisesRegex(transport.ReviewTransportError, code):
                self.run_fake(mode)

    def test_request_and_deadline_limits_fail_before_any_rpc(self):
        cases = [({"text": "x" * transport.MAX_PACKET_BYTES}, {}, 1),
                 ({}, {"text": "x" * transport.MAX_SCHEMA_BYTES}, 1),
                 ({"nonfinite": math.nan}, {}, 1), ({}, {}, 0),
                 ({}, {}, 301), ({}, {}, True), ({}, {}, math.inf)]
        for packet, schema, timeout in cases:
            with self.subTest(timeout=timeout):
                process = self.server()
                with self.assertRaises(transport.ReviewTransportError):
                    transport._run_protocol(process, packet, schema, cwd=Path("/private/tmp"), timeout=timeout)
                self.assertIsNotNone(process.poll())

    def test_stream_and_event_limits(self):
        with patch.object(transport, "MAX_STREAM_BYTES", 100):
            with self.assertRaises(transport.ReviewTransportError):
                self.run_fake()
        with patch.object(transport, "MAX_EVENTS", 2):
            with self.assertRaisesRegex(transport.ReviewTransportError, "event_limit_exceeded"):
                self.run_fake()


if __name__ == "__main__":
    unittest.main()

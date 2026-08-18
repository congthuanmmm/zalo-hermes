import test from "node:test";
import assert from "node:assert/strict";
import { normalizeMessage, publicGroup } from "../../sidecar/protocol.mjs";

test("normalizes a direct text message", () => {
  const result = normalizeMessage({ type: 0, threadId: "user-1", isSelf: false, data: { uidFrom: "user-1", msgId: "m-1", content: "xin chào", dName: "Khách" } });
  assert.equal(result.event.threadType, "user");
  assert.equal(result.event.isText, true);
});

test("normalizes media and group mention", () => {
  const result = normalizeMessage({ type: 1, threadId: "group-1", isSelf: false, data: { uidFrom: "user-2", msgId: "m-2", content: { type: "image" }, mentions: [{ uid: "bot-1" }] } });
  assert.equal(result.event.threadType, "group");
  assert.equal(result.event.isText, false);
  assert.deepEqual(result.event.mentions, ["bot-1"]);
});

test("formats a public group result without member identities", () => {
  assert.deepEqual(publicGroup("group-1", { name: "Nhóm thử", totalMember: 12 }), { id: "group-1", name: "Nhóm thử", memberCount: 12 });
});

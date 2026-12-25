import { expect, it } from "vitest";

import { parseSession } from "@/lib/session";

const user = { id: 7, email: "fan@example.com", name: "Fan", role: "fan" };

it("reads a stored login", () => {
  const session = { token: "abc", user };
  expect(parseSession(JSON.stringify(session))).toEqual(session);
  expect(parseSession(null)).toBeNull();
});

it.each(["5", '"abc"', "{}", "[]", "true", '{"token":"x"}', '{"token":5,"user":{}}'])(
  "treats %s as logged out instead of crashing",
  (raw) => expect(parseSession(raw)).toBeNull(),
);

import { afterEach, describe, expect, it, vi } from "vitest";

import {
  getNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  notificationLink,
} from "./notifications";

import type { AppNotification } from "../types/notification";
import { apiFetch } from "./client";

vi.mock("./client");

afterEach(() => vi.resetAllMocks());

describe("notifications API", () => {
  it("calls the right endpoints", async () => {
    vi.mocked(apiFetch).mockResolvedValue({});

    await getNotifications();
    expect(apiFetch).toHaveBeenLastCalledWith("/notifications?unread_only=false");

    await getNotifications(true);
    expect(apiFetch).toHaveBeenLastCalledWith("/notifications?unread_only=true");

    await markNotificationRead(4);
    expect(apiFetch).toHaveBeenLastCalledWith("/notifications/4/read", { method: "POST" });

    await markAllNotificationsRead();
    expect(apiFetch).toHaveBeenLastCalledWith("/notifications/read-all", { method: "POST" });
  });
});

describe("JA-5 job alert navigation", () => {
  const makeNotification = (
    overrides: Partial<AppNotification> = {}
  ): AppNotification => ({
    id: 1,
    type: "job_alert",
    message: "A new job matches your saved search",
    is_read: false,
    created_at: "2026-11-30T10:00:00Z",
    application_id: null,
    interview_at: null,
    job_id: 42,
    ...overrides,
  });

  it("links a job alert to its job detail page", () => {
    expect(notificationLink(makeNotification())).toBe("/jobs/42");
  });

  it("links to the jobs list when the job was deleted", () => {
    expect(notificationLink(makeNotification({ job_id: null }))).toBe("/jobs");
  });

  it("preserves existing notification destinations", () => {
    expect(
      notificationLink(
        makeNotification({ type: "application_received" })
      )
    ).toBe("/recruiter");

    expect(
      notificationLink(
        makeNotification({ type: "status_changed" })
      )
    ).toBe("/applications");
  });
});

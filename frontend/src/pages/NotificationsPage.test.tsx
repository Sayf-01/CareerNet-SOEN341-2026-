import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";

import NotificationsPage from "./NotificationsPage";
import {
  getNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../api/notifications";
import type { AppNotification } from "../types/notification";

vi.mock("../api/notifications", async (importOriginal) => {
  const real =
    await importOriginal<typeof import("../api/notifications")>();

  return {
    ...real,
    getNotifications: vi.fn(),
    markAllNotificationsRead: vi.fn(),
    markNotificationRead: vi.fn(),
  };
});

const mockNavigate = vi.fn();

vi.mock("react-router-dom", async (importOriginal) => {
  const real =
    await importOriginal<typeof import("react-router-dom")>();

  return {
    ...real,
    useNavigate: () => mockNavigate,
  };
});

const INVITE: AppNotification = {
  id: 1, type: "interview_invited", message: "You are invited to an interview", is_read: false,
  created_at: "2026-11-14T10:00:00Z", application_id: 4, interview_at: "2026-11-20T15:00:00Z",job_id: null,
};
const OLD: AppNotification = {
  id: 2, type: "status_changed", message: "Your application is under review", is_read: true,
  created_at: "2026-11-10T10:00:00Z", application_id: 3, interview_at: null,job_id: null,
};

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  mockNavigate.mockClear();
});

describe("NotificationsPage", () => {
  it("lists notifications, highlights unread ones and shows the interview date", async () => {
    vi.mocked(getNotifications).mockResolvedValue({ items: [INVITE, OLD], unread_count: 1 });
    render(<NotificationsPage />);

    expect(await screen.findByText("You are invited to an interview")).toBeInTheDocument();
    expect(screen.getByText("Your application is under review")).toBeInTheDocument();
    expect(screen.getByText(`Interview: ${new Date(INVITE.interview_at!).toLocaleString()}`)).toBeInTheDocument();
    expect(screen.getByTestId("notification-1")).toHaveAttribute("data-unread", "true");
    expect(screen.getByTestId("notification-2")).toHaveAttribute("data-unread", "false");
  });

  it("Mark all as read calls the API and updates the list", async () => {
    vi.mocked(getNotifications).mockResolvedValue({ items: [INVITE, OLD], unread_count: 1 });
    vi.mocked(markAllNotificationsRead).mockResolvedValue({ updated: 1 });
    render(<NotificationsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Mark all as read" }));

    expect(markAllNotificationsRead).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("button", { name: "Mark all as read" })).toBeDisabled();
    expect(screen.getByTestId("notification-1")).toHaveAttribute("data-unread", "false");
  });

  it("shows the empty state", async () => {
    vi.mocked(getNotifications).mockResolvedValue({ items: [], unread_count: 0 });
    render(<NotificationsPage />);

    expect(await screen.findByText("No notifications yet")).toBeInTheDocument();
  });

  it("shows the error when loading fails", async () => {
    vi.mocked(getNotifications).mockRejectedValue(new Error("Not authenticated"));
    render(<NotificationsPage />);

    expect(await screen.findByText("Not authenticated")).toBeInTheDocument();
  });

  it("JA-5: opens a matching job and marks its alert as read", async () => {
    vi.mocked(getNotifications).mockResolvedValue({
      items: [{
        ...INVITE,
        id: 42,
        type: "job_alert",
        message: "New software developer job",
        application_id: null,
        interview_at: null,
        job_id: 75,
      }],
      unread_count: 1,
    });

    vi.mocked(markNotificationRead).mockResolvedValue({
      ...INVITE,
      id: 42,
      type: "job_alert",
      is_read: true,
      application_id: null,
      interview_at: null,
      job_id: 75,
    });

    render(<NotificationsPage />);

    fireEvent.click(
      await screen.findByRole("button", {
        name: "New software developer job",
      })
    );

    await waitFor(() => {
      expect(markNotificationRead).toHaveBeenCalledWith(42);
      expect(mockNavigate).toHaveBeenCalledWith("/jobs/75");
    });

    expect(screen.getByTestId("notification-42"))
      .toHaveAttribute("data-unread", "false");
  });

  it("JA-5: opens the jobs list when the job no longer exists", async () => {
    vi.mocked(getNotifications).mockResolvedValue({
      items: [{
        ...INVITE,
        id: 43,
        type: "job_alert",
        message: "Matching job unavailable",
        application_id: null,
        interview_at: null,
        job_id: null,
        is_read: true,
      }],
      unread_count: 0,
    });

    render(<NotificationsPage />);

    fireEvent.click(
      await screen.findByRole("button", {
        name: "Matching job unavailable",
      })
    );

    expect(mockNavigate).toHaveBeenCalledWith("/jobs");
    expect(markNotificationRead).not.toHaveBeenCalled();
  });
  it("JA-5: still opens the job when marking the alert as read fails", async () => {
    vi.mocked(getNotifications).mockResolvedValue({
      items: [{
        ...INVITE,
        id: 44,
        type: "job_alert",
        message: "New matching job available",
        application_id: null,
        interview_at: null,
        job_id: 75,
        is_read: false,
      }],
      unread_count: 1,
    });

    vi.mocked(markNotificationRead).mockRejectedValue(
      new Error("Network error")
    );

    render(<NotificationsPage />);

    fireEvent.click(
      await screen.findByRole("button", {
        name: "New matching job available",
      })
    );

    await waitFor(() => {
      expect(markNotificationRead).toHaveBeenCalledWith(44);
      expect(mockNavigate).toHaveBeenCalledWith("/jobs/75");
    });

    // The notification remains unread because the API request failed.
    expect(screen.getByTestId("notification-44"))
      .toHaveAttribute("data-unread", "true");
  });
});

// Matches the backend's NotificationItem / NotificationList (LA-7).
export type NotificationType =
  | "application_received"
  | "status_changed"
  | "interview_invited"
  | "interview_reminder"
  | "job_alert";

export interface AppNotification {
  id: number;
  type: NotificationType;
  message: string;
  is_read: boolean;
  created_at: string;
  application_id: number | null;
  interview_at: string | null;
  job_id?: number | null;
}

export interface NotificationList {
  items: AppNotification[];
  unread_count: number;
}

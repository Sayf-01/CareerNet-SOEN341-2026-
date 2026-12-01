from sqlalchemy.orm import Session

from App.crud.notifications import JOB_ALERT, create_notification
from App.job_statuses import OPEN
from App.models.job import Job
from App.models.saved_search import SavedSearch
from App.models.user import User, UserRole


def job_matches(job: Job, search: SavedSearch) -> bool:
    """Apply the saved search's filled filters to a job without querying."""
    keyword = (search.keyword or "").strip().lower()
    location = (search.location or "").strip().lower()
    category = (search.category or "").strip().lower()

    return (
        (not keyword or any(
            keyword in (value or "").lower()
            for value in (job.title, job.company, job.description)
        ))
        and (not location or location == (job.location or "").lower())
        and (not category or category == (job.category or "").lower())
    )


def create_job_alerts(db: Session, job: Job) -> int:
    """Create alerts for a flushed job in the caller's transaction."""
    if job.status != OPEN:
        return 0

    searches = (
        db.query(SavedSearch)
        .join(User, SavedSearch.user_id == User.id)
        .filter(User.role == UserRole.JOB_SEEKER, User.id != job.recruiter_id)
    )
    recipient_ids = {search.user_id for search in searches if job_matches(job, search)}
    message = f"New job matching your search: {job.title} at {job.company}"
    event_key = f"job_alert:{job.id}"
    created = 0
    for user_id in sorted(recipient_ids):
        # The helper enforces the message limit and checks the per-user event key.
        notification = create_notification(
            db, user_id, JOB_ALERT, message, job_id=job.id, event_key=event_key
        )
        if notification is not None:
            created += 1
    return created

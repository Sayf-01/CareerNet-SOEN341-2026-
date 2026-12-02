from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func
from App.database.base import Base


class SavedSearch(Base):
    # A job search a job seeker saved, so they get a job alert when a matching job is posted (JA-1).

    __tablename__ = "saved_searches"

    # Primary key
    id = Column(Integer, primary_key=True)

    # Who saved it (deleted together with the user)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # The same filters as the Jobs page. Blank filters are stored as None, not ""
    keyword = Column(String(100), nullable=True)
    location = Column(String(100), nullable=True)
    category = Column(String(100), nullable=True)

    # Set by the database when the row is saved
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

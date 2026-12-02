from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from App.core.dependencies import get_current_user
from App.crud import saved_searches as saved_search_crud
from App.database.connection import get_db
from App.models.user import User, UserRole
from App.schemas.saved_search import SavedSearchCreate, SavedSearchList, SavedSearchOut

# Save, list and delete job searches, so job seekers get job alerts (JA-2).
router = APIRouter(prefix="/saved-searches", tags=["saved searches"])

JOB_SEEKERS_ONLY = "Only job seekers can save searches."
NOT_FOUND = "Saved search not found."


def require_job_seeker(user: User) -> None:
    if user.role != UserRole.JOB_SEEKER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=JOB_SEEKERS_ONLY)


@router.post("", response_model=SavedSearchOut, status_code=status.HTTP_201_CREATED)
def save_search(
    data: SavedSearchCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Saves a search for the current job seeker."""
    require_job_seeker(current_user)
    try:
        search = saved_search_crud.create(db, current_user.id, data.keyword, data.location, data.category)
    except saved_search_crud.SavedSearchError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from None
    db.commit()
    return search


@router.get("", response_model=SavedSearchList)
def my_saved_searches(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The current job seeker's saved searches, newest first."""
    require_job_seeker(current_user)
    return SavedSearchList(items=saved_search_crud.list_for_user(db, current_user.id))


@router.delete("/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_search(
    search_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes one of the current job seeker's searches. Someone else's, or a missing one, gives 404."""
    require_job_seeker(current_user)
    if not saved_search_crud.delete(db, current_user.id, search_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
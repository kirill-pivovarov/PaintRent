import logging
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
import grpc

from app.grpc import rec_service_pb2_grpc
from app.grpc import rec_service_pb2
from app.api.deps import require_role
from app.db.deps import get_db
from app.db.crud import painting_crud
from app.db.crud.painting import painting_list
from app.db.model import OrderItem, Painting, UserRole, User
from app.schemas import JWTPayload
from app.schemas.painting import PaintingRead, PaintingCreate, PaintingUpdate
from app.settings import get_settings

logger = logging.getLogger("uvicorn.error.gateway")
router = APIRouter(prefix="/paintings", tags=["Paintings"])

# ---------- зависимости ----------
async def get_painting_or_404(
    painting_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Painting:
    """Достает картину по id из path или бросает 404."""
    painting = await painting_crud.get_by_id(db, painting_id)

    if not painting:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Painting not found")
    return painting


def require_owner_or_admin(
    painting: Painting = Depends(get_painting_or_404),
    jwt_payload: JWTPayload = Depends(require_role(UserRole.PARTNER, UserRole.ADMIN)),
) -> Painting:
    """Проверяет, что текущий пользователь — владелец картины или ADMIN.
    Возвращает уже загруженную картину."""
    if jwt_payload.role != UserRole.ADMIN and painting.partner_id != jwt_payload.sub:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your painting")
    return painting


# ---------- Публичные запросы ------------
# Публичный каталог (не требует токена)
@router.get("/", response_model=List[PaintingRead])
async def get_all_paintings(db: AsyncSession = Depends(get_db)):
    """Получить список картин.
    Если only_available=true, вернет только картины со статусом AVAILABLE."""
    return await painting_list(db, only_available=True)

@router.get("/recomendation/{count}", response_model=List[PaintingRead])
async def get_recomendation(count: int, db: AsyncSession = Depends(get_db)):
    ids = [str(painting.id) for painting in await painting_list(db)]
    async with grpc.aio.insecure_channel(get_settings().rec_service_url) as channel: 
        
        stub = rec_service_pb2_grpc.RecommendationServiceStub(channel)
        
        try:
            logger.info("Requesting recommendations (candidates=%d, requested=%d)", len(ids), count)
            response = await stub.GetRecommendation(
                rec_service_pb2.RecommendationRequest(
                    painting_ids=ids,
                    count=count
                )
            )

            recommended_ids = list(response.painting_ids)
            logger.info("Recommendations received (count=%d)", len(recommended_ids))
            return [await painting_crud.get_by_id(db, id) for id in recommended_ids]
            
        except grpc.RpcError as e:
            logger.error("Recommendation request failed (grpc_status=%s)", e.code())
            raise HTTPException(
                status_code=503, 
                detail=f"Рекомендательный сервис недоступен: {e.details()}"
            )


# Список своих картин
@router.get("/my", response_model=list[PaintingRead])
async def get_my_paintings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.PARTNER, UserRole.ADMIN)),
):
    return await painting_crud.get_by_partner(db, current_user.id)


# Получить одну картину
@router.get("/{painting_id}", response_model=PaintingRead)
async def get_painting(painting: Painting = Depends(get_painting_or_404)):
    """Получить одну картину."""
    return painting


# ----------- partner/admin -----------
# Создать картину
@router.post("/", response_model=PaintingRead, status_code=status.HTTP_201_CREATED)
async def create_painting(
    data: PaintingCreate,
    db: AsyncSession = Depends(get_db),
    jwt_payload: JWTPayload = Depends(require_role(UserRole.PARTNER, UserRole.ADMIN))
):
    """Создать картину (только PARTNER или ADMIN)."""

    painting = await painting_crud.create(
        db,
        jwt_payload.sub,
        data
    )
    return painting


# Обновить картину
@router.patch("/{painting_id}", response_model=PaintingRead)
async def update_painting(
    data: PaintingUpdate,
    painting: Painting = Depends(get_painting_or_404),
    jwt_payload: JWTPayload = Depends(require_role(UserRole.PARTNER, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db)
):

    """Обновить картину (только владелец или ADMIN)."""
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(painting, field, value)
    await db.flush()
    return painting

# Удалить картину
@router.delete("/{painting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_painting(
    painting: Painting = Depends(require_owner_or_admin),
    db: AsyncSession = Depends(get_db)
):
    """Удалить картину (только владелец или ADMIN)."""
    if await db.scalar(select(exists().where(OrderItem.painting_id == painting.id))):
        raise HTTPException(status.HTTP_409_CONFLICT, "Painting is referenced by an order.")
    await painting_crud.delete(db, painting)
    return None

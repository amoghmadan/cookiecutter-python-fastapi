from fastapi import APIRouter

urlpatterns: list[APIRouter] = []

v1: APIRouter = APIRouter(prefix="/v1")
for router in urlpatterns:
    v1.include_router(router)

__all__ = ["v1"]

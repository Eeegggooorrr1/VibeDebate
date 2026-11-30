from dataclasses import dataclass
from vibedebate.repositories.catalog.repository import CategoryRepository
from vibedebate.schemas.responses.catalog import CategoryResponse
from vibedebate.schemas.responses.catalog import TopicResponse, PersonaResponse
from uuid import UUID
from vibedebate.repositories.catalog.reads import CatalogReadRepository


@dataclass
class CategoryService:
    category_repository: CatalogReadRepository

    async def list_topics(
        self,
        category_id: UUID | None,
        limit: int,
        offset: int,
    ) -> list[TopicResponse]:
        return [
            TopicResponse.model_validate(t)
            for t in await self.category_repository.topics(category_id, limit, offset)
        ]

    async def list_personas(
        self,
    ) -> list[PersonaResponse]:
        return [
            PersonaResponse.model_validate(p)
            for p in await self.category_repository.personas()
        ]

    async def list_active_categories(
        self,
    ) -> list[CategoryResponse]:
        return [
            CategoryResponse.model_validate(category)
            for category in await self.category_repository.categories()
        ]

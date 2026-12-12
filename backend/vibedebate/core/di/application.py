from dishka import Provider, Scope, provide
from vibedebate.repositories.accounts.user import UserRepository
from vibedebate.repositories.accounts.questionnaire import UserQuestionnaireRepository
from vibedebate.repositories.catalog.repository import CategoryRepository
from vibedebate.repositories.accounts.audit import AuditRepository
from vibedebate.services.user.tokens import TokenVerifier
from vibedebate.services.user.keycloak import KeycloakUserClient
from vibedebate.services.user.profile import UserService
from vibedebate.services.user.administration import UserAdministrationService
from vibedebate.services.catalog.categories import CategoryService
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.repositories.catalog.reads import (
    CatalogReadRepository,
    CachedCatalogReadRepository,
    PostgresCatalogReadRepository,
)
from vibedebate.repositories.cache.read_cache import ReadCache
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from vibedebate.core.config.admin import AdminAnalyticsSettings
from vibedebate.repositories.administration.activity import AdminActivityRepository
from vibedebate.repositories.administration.usage import AdminUsageRepository
from vibedebate.repositories.administration.users import AdminUserRepository
from vibedebate.services.admin_analytics import AdminAnalyticsService
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.services.usage import UsageService
from vibedebate.repositories.usage.payments import PaymentRepository
from vibedebate.services.payments.config import PaymentSettings
from vibedebate.services.payments.interfaces import PaymentProvider
from vibedebate.services.payments.service import PaymentService
from vibedebate.services.payments.yookassa import YooKassaProvider


class ApplicationProvider(Provider):
    @provide(scope=Scope.APP)
    def payment_settings(self) -> PaymentSettings:
        return PaymentSettings()

    payment_repository = provide(PaymentRepository, scope=Scope.APP)
    payment_gateway = provide(YooKassaProvider, provides=PaymentProvider, scope=Scope.APP)
    payments = provide(PaymentService, scope=Scope.APP)
    usage_repository = provide(UsageRepository, scope=Scope.REQUEST)
    usage = provide(UsageService, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    def admin_analytics_settings(self) -> AdminAnalyticsSettings:
        return AdminAnalyticsSettings()

    admin_activity = provide(AdminActivityRepository, scope=Scope.REQUEST)
    admin_usage = provide(AdminUsageRepository, scope=Scope.REQUEST)
    admin_users = provide(AdminUserRepository, scope=Scope.REQUEST)
    admin_analytics = provide(AdminAnalyticsService, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    def catalog_reads(
        self, factory: async_sessionmaker[AsyncSession], cache: ReadCache
    ) -> CatalogReadRepository:
        return CachedCatalogReadRepository(
            PostgresCatalogReadRepository(factory), cache
        )

    verifier = provide(TokenVerifier, scope=Scope.APP)
    keycloak_client = provide(KeycloakUserClient, scope=Scope.APP)
    user_repository = provide(UserRepository, scope=Scope.REQUEST)
    questionnaire_repository = provide(UserQuestionnaireRepository, scope=Scope.REQUEST)
    category_repository = provide(CategoryRepository, scope=Scope.REQUEST)
    audit_repository = provide(AuditRepository, scope=Scope.REQUEST)
    profile_service = provide(UserService, scope=Scope.REQUEST)
    administration_service = provide(UserAdministrationService, scope=Scope.REQUEST)
    category_service = provide(CategoryService, scope=Scope.REQUEST)
    seed_service = provide(SeedService, scope=Scope.REQUEST)

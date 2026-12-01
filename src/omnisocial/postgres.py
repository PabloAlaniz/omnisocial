"""`pip install omnisocial[postgres]`"""

from omnisocial.adapters.stores.postgres import (
    SCHEMA,
    PostgresAssetRepository,
    PostgresAuthorizationStateStore,
    PostgresConnectionRepository,
    PostgresMetricHistory,
    PostgresPublicationRepository,
    PostgresQuotaLedger,
    PostgresRateLimitStore,
    PostgresServerAppStore,
    create_schema,
)

__all__ = [
    "SCHEMA",
    "PostgresAssetRepository",
    "PostgresAuthorizationStateStore",
    "PostgresConnectionRepository",
    "PostgresMetricHistory",
    "PostgresPublicationRepository",
    "PostgresQuotaLedger",
    "PostgresRateLimitStore",
    "PostgresServerAppStore",
    "create_schema",
]

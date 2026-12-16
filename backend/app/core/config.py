from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración global de la aplicación cargada desde variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Leña y Sabor POS"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+asyncpg://pos_user:changeme_postgres_password@postgres:5432/lena_sabor_pos"
    )
    database_url_sync: str = (
        "postgresql+psycopg://pos_user:changeme_postgres_password@postgres:5432/lena_sabor_pos"
    )
    redis_url: str = "redis://redis:6379/0"

    minio_endpoint: str = "minio:9000"
    minio_root_user: str = "minioadmin"
    minio_root_password: str = "changeme_minio_password"
    minio_bucket: str = "lena-sabor-tickets"
    minio_use_ssl: bool = False

    jwt_secret_key: str = "changeme_jwt_secret_key_at_least_32_characters"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    backend_cors_origins: str = "http://localhost:15173"

    @property
    def cors_origins_list(self) -> list[str]:
        """Devuelve la lista de orígenes permitidos para CORS."""
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]


settings = Settings()

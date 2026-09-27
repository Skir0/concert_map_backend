import os


# Import the application without requiring production database configuration.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://localhost/concerts")

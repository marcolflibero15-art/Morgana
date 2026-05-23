from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from core.config import (
    QDRANT_API_KEY,
    QDRANT_URL
)

client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY
)

COLLECTION_NAME = "memories"

collections = client.get_collections().collections

existing = [c.name for c in collections]

if COLLECTION_NAME not in existing:

    client.create_collection(
        collection_name=COLLECTION_NAME,

        vectors_config=VectorParams(
            size=384,
            distance=Distance.COSINE
        )
    )

    print(f"Collection '{COLLECTION_NAME}' creata.")

else:

    print(f"Collection '{COLLECTION_NAME}' già esistente.")
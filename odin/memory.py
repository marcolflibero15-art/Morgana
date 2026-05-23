from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance

from core.config import QDRANT_URL, QDRANT_API_KEY

client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY
)

COLLECTION = "odin_memory"


def init():

    existing = [c.name for c in client.get_collections().collections]

    if COLLECTION not in existing:

        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(
                size=384,
                distance=Distance.COSINE
            )
        )

        print("[ODIN] Memory brain created")


def store(point):
    client.upsert(
        collection_name=COLLECTION,
        points=[point]
    )


def search(vector, limit=5):
    return client.query_points(
        collection_name=COLLECTION,
        query=vector,
        limit=limit
    )
def store(point):
    client.upsert(
        collection_name=COLLECTION,
        points=[point]
    )


def search(vector, limit=5):
    return client.query_points(
        collection_name=COLLECTION,
        query=vector,
        limit=limit
    )
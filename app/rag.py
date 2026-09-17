from pathlib import Path

from openai import OpenAI
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SimpleField,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    VectorSearch,
    HnswAlgorithmConfiguration,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery

from app.config import (
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
    AZURE_SEARCH_ENDPOINT,
    AZURE_SEARCH_API_KEY,
    AZURE_SEARCH_INDEX_NAME,
)


# -----------------------------
# 1. Connect to Azure OpenAI
# -----------------------------

openai_client = OpenAI(
    api_key=AZURE_OPENAI_API_KEY,
    base_url=f"{AZURE_OPENAI_ENDPOINT.rstrip('/')}/openai/v1/",
)


# -----------------------------
# 2. Connect to Azure AI Search
# -----------------------------

search_credential = AzureKeyCredential(AZURE_SEARCH_API_KEY)

index_client = SearchIndexClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    credential=search_credential,
)

search_client = SearchClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    index_name=AZURE_SEARCH_INDEX_NAME,
    credential=search_credential,
)


# -----------------------------
# 3. Create embeddings
# -----------------------------

def create_embedding(text: str):
    response = openai_client.embeddings.create(
        model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
        input=text,
    )

    return response.data[0].embedding


# -----------------------------
# 4. Create Azure Search index
# -----------------------------

def create_index():
    fields = [
        SimpleField(
            name="id",
            type=SearchFieldDataType.String,
            key=True,
        ),

        SimpleField(
            name="policy_number",
            type=SearchFieldDataType.String,
            filterable=True,
        ),

        SearchableField(
            name="content",
            type=SearchFieldDataType.String,
        ),

        SearchField(
            name="content_vector",
            type=SearchFieldDataType.Collection(
                SearchFieldDataType.Single
            ),
            searchable=True,
            vector_search_dimensions=1536,
            vector_search_profile_name="vector-profile",
        ),
    ]

    vector_search = VectorSearch(
        algorithms=[
            HnswAlgorithmConfiguration(
                name="hnsw-config"
            )
        ],
        profiles=[
            VectorSearchProfile(
                name="vector-profile",
                algorithm_configuration_name="hnsw-config",
            )
        ],
    )

    index = SearchIndex(
        name=AZURE_SEARCH_INDEX_NAME,
        fields=fields,
        vector_search=vector_search,
    )

    index_client.create_or_update_index(index)

    print("Azure AI Search index created.")


# -----------------------------
# 5. Upload sample policy
# -----------------------------

def upload_policy():
    policy_path = Path(
        "data/sample_policies/POL-10234.txt"
    )

    policy_text = policy_path.read_text(
        encoding="utf-8"
    )

    embedding = create_embedding(policy_text)

    document = {
        "id": "POL-10234-1",
        "policy_number": "POL-10234",
        "content": policy_text,
        "content_vector": embedding,
    }

    search_client.upload_documents(
        documents=[document]
    )

    print("Policy uploaded successfully.")


# -----------------------------
# 6. Retrieve relevant policy
# -----------------------------

def retrieve_policy(query: str, policy_number: str):
    query_vector = create_embedding(query)

    vector_query = VectorizedQuery(
        vector=query_vector,
        k_nearest_neighbors=3,
        fields="content_vector",
    )

    results = search_client.search(
        search_text=None,
        vector_queries=[vector_query],
        filter=f"policy_number eq '{policy_number}'",
        select=["policy_number", "content"],
    )

    return [
        result["content"]
        for result in results
    ]


# -----------------------------
# 7. Build everything
# -----------------------------

def build_index():
    create_index()
    upload_policy()


if __name__ == "__main__":
    build_index()
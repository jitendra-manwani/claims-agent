# =========================================================
# IMPORT LIBRARIES
# =========================================================

# re = Regular Expressions.
# We use this to find text patterns inside policy documents.
# Example:
# "Policy Number: POL-10234"
# We can extract only "POL-10234".
import re


# OpenAI client.
# We use this library to communicate with our Azure-hosted
# embedding model: text-embedding-3-small.
from openai import OpenAI


# AzureKeyCredential wraps our Azure AI Search API key
# so that the Azure SDK can authenticate us.
from azure.core.credentials import AzureKeyCredential


# BlobServiceClient lets Python communicate with
# Azure Blob Storage.
#
# Blob Storage contains our actual .txt policy documents.
from azure.storage.blob import BlobServiceClient


# SearchClient is used to:
# - upload documents into Azure AI Search
# - search/retrieve documents from Azure AI Search
from azure.search.documents import SearchClient


# SearchIndexClient is different from SearchClient.
#
# SearchIndexClient manages the STRUCTURE of the index.
# Example:
#   create index
#   define fields
#   modify index
#
# SearchClient works with the actual DATA inside the index.
from azure.search.documents.indexes import SearchIndexClient


# These classes allow us to define what our
# Azure AI Search index looks like.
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


# VectorizedQuery is used when we want to perform
# vector similarity search.
#
# Example:
#
# "car damaged in parking lot"
#
# becomes a vector and Azure searches for policy
# vectors that are closest to it.
from azure.search.documents.models import VectorizedQuery


# =========================================================
# IMPORT OUR CONFIGURATION
# =========================================================

# These variables originally come from our .env file.
#
# Flow:
#
# .env
#   ↓
# config.py
#   ↓
# rag.py
#
# This means we don't hardcode passwords/API keys here.

from app.config import (

    # Azure OpenAI location/address
    AZURE_OPENAI_ENDPOINT,

    # Secret API key for Azure OpenAI
    AZURE_OPENAI_API_KEY,

    # Name of our embedding deployment
    # currently text-embedding-3-small
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT,


    # Azure AI Search URL
    AZURE_SEARCH_ENDPOINT,

    # Azure AI Search Admin Key
    AZURE_SEARCH_API_KEY,

    # Name of our search index
    # Example: policy-documents
    AZURE_SEARCH_INDEX_NAME,


    # Connection information for our Storage Account
    AZURE_STORAGE_CONNECTION_STRING,

    # Blob container containing the 10 policy files
    # insurance-policies
    AZURE_STORAGE_CONTAINER_NAME,
)


# =========================================================
# 1. CONNECT TO AZURE OPENAI
# =========================================================

# Here we create an OpenAI client object.
#
# Think of "openai_client" as a telephone that allows
# our Python program to call Azure OpenAI.

openai_client = OpenAI(

    # This proves we are allowed to use the service.
    api_key=AZURE_OPENAI_API_KEY,

    # This tells Python where our Azure OpenAI service lives.
    #
    # Example:
    # https://claims-openai-jm01.openai.azure.com
    #
    # rstrip('/') removes a slash from the end if it exists.
    #
    # Then we add:
    # /openai/v1/
    base_url=f"{AZURE_OPENAI_ENDPOINT.rstrip('/')}/openai/v1/",
)


# =========================================================
# 2. CONNECT TO AZURE AI SEARCH
# =========================================================

# First wrap our Search admin key as an Azure credential.

search_credential = AzureKeyCredential(
    AZURE_SEARCH_API_KEY
)


# ---------------------------------------------------------
# INDEX CLIENT
# ---------------------------------------------------------

# This client manages the SEARCH INDEX ITSELF.
#
# Think:
#
# SearchIndexClient
#       ↓
# create/delete/change "policy-documents"

index_client = SearchIndexClient(

    # Where is our Azure Search service?
    endpoint=AZURE_SEARCH_ENDPOINT,

    # How do we prove we are allowed to use it?
    credential=search_credential,
)


# ---------------------------------------------------------
# SEARCH CLIENT
# ---------------------------------------------------------

# This client manages data INSIDE the index.
#
# Think:
#
# policy-documents
#       ↓
# upload policies
# search policies

search_client = SearchClient(

    endpoint=AZURE_SEARCH_ENDPOINT,

    # This tells Azure which specific index to use.
    index_name=AZURE_SEARCH_INDEX_NAME,

    credential=search_credential,
)


# =========================================================
# 3. CONNECT TO AZURE BLOB STORAGE
# =========================================================

# Blob Storage contains our actual policy files.
#
# Example:
#
# Azure Storage Account
#       ↓
# insurance-policies
#       ↓
# POL-10234.txt
# POL-10235.txt
# POL-20201.txt
# etc.


# Create a connection to the Storage Account.

blob_service_client = (
    BlobServiceClient.from_connection_string(

        # The connection string contains:
        # - storage account name
        # - authentication information
        #
        # It comes from our .env file.
        AZURE_STORAGE_CONNECTION_STRING
    )
)


# Now connect to one specific container:
#
# insurance-policies

container_client = (
    blob_service_client.get_container_client(
        AZURE_STORAGE_CONTAINER_NAME
    )
)


# =========================================================
# 4. CREATE EMBEDDINGS
# =========================================================

def create_embedding(text: str):
    """
    Convert text into a numerical vector.

    Example:

    "Car collision damage is covered"

                  ↓

    text-embedding-3-small

                  ↓

    [0.021, -0.44, 0.77, ...]

    These numbers represent the meaning of the text.
    """

    # Send the text to our Azure embedding model.

    response = openai_client.embeddings.create(

        # Which model deployment should Azure use?
        model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT,

        # What text should be converted into an embedding?
        input=text,
    )


    # Azure gives us a response object containing
    # lots of information.
    #
    # We only want the actual embedding/vector.

    return response.data[0].embedding


# =========================================================
# 5. CREATE THE AZURE AI SEARCH INDEX
# =========================================================

def create_index():

    """
    Create the structure of our Azure AI Search index.

    Think of an index almost like a database table.

    Each row/document will contain:

    id
    policy_number
    insurance_type
    policyholder
    content
    content_vector
    """


    # -----------------------------------------------------
    # Define fields in our Search index
    # -----------------------------------------------------

    fields = [


        # -------------------------------------------------
        # UNIQUE DOCUMENT ID
        # -------------------------------------------------

        SimpleField(

            # Field will be called "id"
            name="id",

            # It stores text/string values
            type=SearchFieldDataType.String,

            # key=True means:
            # this field uniquely identifies each document.
            #
            # Similar to a primary key in SQL.
            key=True,
        ),


        # -------------------------------------------------
        # POLICY NUMBER
        # -------------------------------------------------

        SimpleField(

            name="policy_number",

            type=SearchFieldDataType.String,

            # filterable=True is extremely important.
            #
            # It allows us to say:
            #
            # Search ONLY policy POL-10234
            #
            # instead of searching all customers' policies.
            filterable=True,
        ),


        # -------------------------------------------------
        # INSURANCE TYPE
        # -------------------------------------------------

        SimpleField(

            name="insurance_type",

            type=SearchFieldDataType.String,

            # Allows filtering:
            #
            # insurance_type eq 'Auto'
            filterable=True,
        ),

        SimpleField(
            name="section",
            type=SearchFieldDataType.String,
            filterable=True,
        ),

        # -------------------------------------------------
        # POLICY HOLDER NAME
        # -------------------------------------------------

        SearchableField(

            name="policyholder",

            type=SearchFieldDataType.String,
        ),


        # -------------------------------------------------
        # ORIGINAL POLICY TEXT
        # -------------------------------------------------

        SearchableField(

            # This contains the full text of the policy.
            name="content",

            type=SearchFieldDataType.String,
        ),


        # -------------------------------------------------
        # POLICY EMBEDDING VECTOR
        # -------------------------------------------------

        SearchField(

            name="content_vector",

            # An embedding is a list of floating-point numbers.
            #
            # Example:
            #
            # [0.12, -0.47, 0.88, ...]
            #
            # So we define this field as a collection/list.
            type=SearchFieldDataType.Collection(
                SearchFieldDataType.Single
            ),

            # This field can participate in vector search.
            searchable=True,


            # text-embedding-3-small gives us
            # 1536 dimensions by default.
            vector_search_dimensions=1536,


            # Which vector-search configuration should Azure use?
            vector_search_profile_name="vector-profile",
        ),
    ]


    # =====================================================
    # CONFIGURE VECTOR SEARCH
    # =====================================================

    # Azure needs to know HOW it should compare vectors.
    #
    # We're using the HNSW algorithm.

    vector_search = VectorSearch(


        # -------------------------------------------------
        # VECTOR SEARCH ALGORITHM
        # -------------------------------------------------

        algorithms=[

            HnswAlgorithmConfiguration(

                # Give this configuration a name.
                name="hnsw-config"
            )
        ],


        # -------------------------------------------------
        # VECTOR SEARCH PROFILE
        # -------------------------------------------------

        profiles=[

            VectorSearchProfile(

                # Name our profile.
                name="vector-profile",

                # Tell it to use the HNSW config above.
                algorithm_configuration_name="hnsw-config",
            )
        ],
    )


    # =====================================================
    # BUILD SEARCH INDEX DEFINITION
    # =====================================================

    index = SearchIndex(

        # Example:
        # policy-documents
        name=AZURE_SEARCH_INDEX_NAME,

        # Fields we defined earlier
        fields=fields,

        # Vector-search configuration
        vector_search=vector_search,
    )


    # =====================================================
    # SEND INDEX DEFINITION TO AZURE
    # =====================================================

    index_client.create_or_update_index(
        index
    )

    print("Azure AI Search index created.")


# =========================================================
# 6. EXTRACT INFORMATION FROM POLICY TEXT
# =========================================================

def extract_policy_metadata(policy_text: str):
    """
    Extract basic metadata from a policy document.

    Returns:
    policy number
    policyholder
    insurance type
    """

    # Find policy number
    policy_match = re.search(
        r"Policy Number:\s*(POL-\d+)",
        policy_text
    )

    # Find policyholder name
    holder_match = re.search(
        r"Policyholder:\s*(.+)",
        policy_text
    )

    # Find insurance type
    type_match = re.search(
        r"Insurance Type:\s*(.+)",
        policy_text
    )

    # Extract values if found
    policy_number = (
        policy_match.group(1).strip()
        if policy_match
        else None
    )

    policyholder = (
        holder_match.group(1).strip()
        if holder_match
        else None
    )

    insurance_type = (
        type_match.group(1).strip()
        if type_match
        else None
    )

    # IMPORTANT:
    # This function must return a dictionary
    return {
        "policy_number": policy_number,
        "policyholder": policyholder,
        "insurance_type": insurance_type,
    }


def split_policy_into_sections(policy_text: str):
    """
    Split one policy into logical sections:
    General Information
    Coverage
    Exclusions
    Claim Requirements
    """

    sections = []

    known_sections = [
        "Coverage:",
        "Exclusions:",
        "Claim Requirements:"
    ]

    # Everything before Coverage becomes General Information
    first_section_position = policy_text.find("Coverage:")

    if first_section_position != -1:

        general_info = policy_text[
            :first_section_position
        ].strip()

        if general_info:
            sections.append(
                {
                    "section": "General Information",
                    "content": general_info
                }
            )

    # Process each named section
    for i, section_name in enumerate(
        known_sections
    ):

        start_position = policy_text.find(
            section_name
        )

        if start_position == -1:
            continue

        # Find where this section ends
        if i + 1 < len(known_sections):

            next_section = known_sections[
                i + 1
            ]

            end_position = policy_text.find(
                next_section
            )

            if end_position == -1:
                end_position = len(
                    policy_text
                )

        else:
            end_position = len(
                policy_text
            )

        section_content = policy_text[
            start_position:end_position
        ].strip()

        sections.append(
            {
                "section": section_name.replace(
                    ":",
                    ""
                ),
                "content": section_content
            }
        )

    return sections

    # -----------------------------------------------------
    # FIND INSURANCE TYPE
    # -----------------------------------------------------

    type_match = re.search(

        # Example:
        #
        # Insurance Type: Auto
        r"Insurance Type:\s*(.+)",

        policy_text
    )


    # -----------------------------------------------------
    # GET ACTUAL VALUES
    # -----------------------------------------------------

    policy_number = (

        # group(1) gives us the part inside (...)
        #
        # POL-10234
        policy_match.group(1).strip()

        if policy_match

        # If nothing was found, use None.
        else None
    )


    policyholder = (

        holder_match.group(1).strip()

        if holder_match

        else None
    )


    insurance_type = (

        type_match.group(1).strip()

        if type_match

        else None
    )
    metadata = extract_policy_metadata(policy_text)

    print(blob.name, metadata)

    # Return everything as a Python dictionary.

    return {
        "policy_number": policy_number,
        "policyholder": policyholder,
        "insurance_type": insurance_type,
    }


# =========================================================
# 7. READ POLICIES FROM AZURE BLOB STORAGE
# =========================================================

def read_policies_from_blob():

    """
    Download all .txt policies from Azure Blob Storage.

    Azure Blob Storage
            ↓
    POL-10234.txt
    POL-10235.txt
    ...
            ↓
    Python reads each file
    """


    # Empty list that will eventually contain
    # all policies.

    policies = []


    # -----------------------------------------------------
    # LOOP THROUGH EVERY FILE IN BLOB STORAGE
    # -----------------------------------------------------

    for blob in container_client.list_blobs():


        # Ignore files that aren't .txt.
        #
        # For example, if somebody uploads:
        #
        # image.jpg
        # README.pdf
        #
        # we skip them.

        if not blob.name.endswith(".txt"):
            continue


        # -------------------------------------------------
        # GET CONNECTION TO ONE BLOB
        # -------------------------------------------------

        blob_client = container_client.get_blob_client(
            blob.name
        )


        # -------------------------------------------------
        # DOWNLOAD THE FILE
        # -------------------------------------------------

        policy_text = (

            blob_client

            # Download the blob
            .download_blob()

            # Read all bytes
            .readall()

            # Convert bytes into readable text
            .decode("utf-8")
        )


        # -------------------------------------------------
        # EXTRACT METADATA
        # -------------------------------------------------

        metadata = extract_policy_metadata(
            policy_text
        )


        # -------------------------------------------------
        # CREATE A PYTHON OBJECT FOR THIS POLICY
        # -------------------------------------------------

        policies.append(

            {

                # Name of blob file
                # Example POL-10234.txt
                "blob_name": blob.name,

                # Full text of the policy
                "content": policy_text,


                # **metadata means:
                #
                # add all fields from the metadata dictionary.
                #
                # So this inserts:
                #
                # policy_number
                # policyholder
                # insurance_type
                **metadata,
            }
        )


    # Return all policies.

    return policies


# =========================================================
# 8. UPLOAD POLICIES INTO AZURE AI SEARCH
# =========================================================

def upload_policies():

    """
    Purpose:
    --------
    Read all policy files from Azure Blob Storage,
    split each policy into smaller logical sections,
    create an embedding for each section,
    and upload all those sections into Azure AI Search.

    Example:

    POL-30102.txt
        ↓
    split into:
        General Information
        Coverage
        Exclusions
        Claim Requirements
        ↓
    create one embedding per section
        ↓
    upload each section as a separate Azure Search document
    """


    # -----------------------------------------------------
    # STEP 1: READ ALL POLICY FILES FROM AZURE BLOB STORAGE
    # -----------------------------------------------------

    # read_policies_from_blob() returns a list of policies.
    #
    # Example:
    #
    # [
    #   {
    #       "blob_name": "POL-10234.txt",
    #       "policy_number": "POL-10234",
    #       "policyholder": "Priya Sharma",
    #       "insurance_type": "Auto",
    #       "content": "full policy text..."
    #   },
    #   ...
    # ]

    policies = read_policies_from_blob()


    # -----------------------------------------------------
    # STEP 2: CREATE AN EMPTY LIST FOR SEARCH DOCUMENTS
    # -----------------------------------------------------

    # We will keep adding section-level documents here.
    #
    # Example:
    #
    # documents = [
    #     Coverage section of POL-10234,
    #     Exclusions section of POL-10234,
    #     Coverage section of POL-10235,
    #     ...
    # ]

    documents = []


    # -----------------------------------------------------
    # STEP 3: LOOP THROUGH EACH POLICY
    # -----------------------------------------------------

    for policy in policies:

        # Print progress so we can see what is being processed.

        print(
            f"Processing {policy['policy_number']} "
            f"from {policy['blob_name']}"
        )


        # -------------------------------------------------
        # STEP 4: SPLIT THIS POLICY INTO SMALLER SECTIONS
        # -------------------------------------------------

        # Instead of embedding the entire policy as one large block,
        # we split it into logical sections.
        #
        # Example result:
        #
        # [
        #   {
        #       "section": "General Information",
        #       "content": "Policy Number: POL-10234 ..."
        #   },
        #   {
        #       "section": "Coverage",
        #       "content": "Coverage: Collision damage ..."
        #   },
        #   {
        #       "section": "Exclusions",
        #       "content": "Exclusions: Intentional damage ..."
        #   }
        # ]

        sections = split_policy_into_sections(
            policy["content"]
        )


        # -------------------------------------------------
        # STEP 5: LOOP THROUGH EACH SECTION
        # -------------------------------------------------

        # enumerate(..., start=1) gives us:
        #
        # i = 1 → first section
        # i = 2 → second section
        # i = 3 → third section
        #
        # We use this number to create a unique document ID.

        for i, section in enumerate(
            sections,
            start=1
        ):


            # ---------------------------------------------
            # STEP 6: GET THE TEXT OF THIS SECTION
            # ---------------------------------------------

            # Example:
            #
            # "Coverage:
            # - Collision damage
            # - Theft
            # ..."

            section_text = section["content"]


            # ---------------------------------------------
            # STEP 7: CREATE EMBEDDING FOR THIS SECTION
            # ---------------------------------------------

            # The text is sent to:
            #
            # text-embedding-3-small
            #
            # It returns a vector such as:
            #
            # [0.021, -0.441, 0.731, ...]
            #
            # This vector represents the meaning of the section.

            embedding = create_embedding(
                section_text
            )


            # ---------------------------------------------
            # STEP 8: BUILD ONE AZURE SEARCH DOCUMENT
            # ---------------------------------------------

            document = {


                # -----------------------------------------
                # UNIQUE DOCUMENT ID
                # -----------------------------------------

                # Example:
                #
                # policy number = POL-30102
                # section number = 2
                #
                # initial:
                # POL-30102-2
                #
                # after removing "-":
                # POL301022
                #
                # Each section needs its own unique ID.

                "id": (
                    f"{policy['policy_number']}"
                    f"-{i}"
                ).replace("-", ""),


                # -----------------------------------------
                # POLICY NUMBER
                # -----------------------------------------

                # Keeps track of which policy this section belongs to.
                #
                # Example:
                # POL-30102

                "policy_number":
                    policy["policy_number"],


                # -----------------------------------------
                # POLICYHOLDER
                # -----------------------------------------

                # Example:
                # Arjun Patel

                "policyholder":
                    policy["policyholder"],


                # -----------------------------------------
                # INSURANCE TYPE
                # -----------------------------------------

                # Example:
                # Travel
                # Auto
                # Home
                # Health

                "insurance_type":
                    policy["insurance_type"],


                # -----------------------------------------
                # SECTION NAME
                # -----------------------------------------

                # Example:
                #
                # Coverage
                # Exclusions
                # Claim Requirements

                "section":
                    section["section"],


                # -----------------------------------------
                # ORIGINAL SECTION TEXT
                # -----------------------------------------

                # Human-readable text returned later by RAG.

                "content":
                    section_text,


                # -----------------------------------------
                # VECTOR / EMBEDDING
                # -----------------------------------------

                # Numerical representation used by
                # Azure AI Search for similarity search.

                "content_vector":
                    embedding,
            }


            # ---------------------------------------------
            # STEP 9: ADD THIS SECTION TO OUR LIST
            # ---------------------------------------------

            # We don't send it to Azure immediately.
            #
            # We first collect all sections in one list.

            documents.append(
                document
            )


    # -----------------------------------------------------
    # STEP 10: UPLOAD ALL DOCUMENTS TO AZURE AI SEARCH
    # -----------------------------------------------------

    # Check that we actually created something.

    if documents:

        # Upload all section-level documents in one call.

        search_client.upload_documents(
            documents=documents
        )


    # -----------------------------------------------------
    # STEP 11: PRINT FINAL RESULT
    # -----------------------------------------------------

    print(
        f"{len(documents)} policy sections uploaded "
        "to Azure AI Search."
    )

# =========================================================
# 9. RETRIEVE A POLICY
# =========================================================

def retrieve_policy(
    query: str,
    policy_number: str
):

    """
    Search for relevant policy content.

    Example:

    query:
       "My luggage was lost"

    policy_number:
       POL-30102

    Azure will:

    1. Convert query into embedding
    2. Compare with policy vectors
    3. Filter only POL-30102
    4. Return relevant policy
    """


    # -----------------------------------------------------
    # CONVERT USER QUERY INTO VECTOR
    # -----------------------------------------------------

    query_vector = create_embedding(
        query
    )


    # -----------------------------------------------------
    # CREATE VECTOR SEARCH REQUEST
    # -----------------------------------------------------

    vector_query = VectorizedQuery(


        # The query vector we're searching with.
        vector=query_vector,


        # Return up to the 3 nearest vectors.
        k_nearest_neighbors=3,


        # Compare against this field.
        fields="content_vector",
    )


    # -----------------------------------------------------
    # SEARCH AZURE AI SEARCH
    # -----------------------------------------------------

    results = search_client.search(


        # We're doing pure vector search,
        # so normal keyword search isn't needed here.
        search_text=None,


        # Pass our vector query.
        vector_queries=[
            vector_query
        ],


        # VERY IMPORTANT:
        #
        # restrict search to one specific policy.
        #
        # Example:
        #
        # policy_number eq 'POL-30102'
        #
        # This prevents retrieving another
        # customer's policy.

        filter=(
            f"policy_number eq "
            f"'{policy_number}'"
        ),


        # We only want these fields back.
        #
        # No need to return the 1536-number vector.

        select=[
    "policy_number",
    "policyholder",
    "insurance_type",
    "section",
    "content",
        ],
    )


    # -----------------------------------------------------
    # FORMAT SEARCH RESULTS
    # -----------------------------------------------------

    return [
    {
        "policy_number":
            result["policy_number"],

        "policyholder":
            result["policyholder"],

        "insurance_type":
            result["insurance_type"],

        "section":
            result["section"],

        "content":
            result["content"],
    }

    for result in results
   ]


# =========================================================
# 10. BUILD THE RAG INDEX
# =========================================================

def build_index():

    # Delete old index if it already exists
    try:
        index_client.delete_index(
            AZURE_SEARCH_INDEX_NAME
        )

        print("Old Azure AI Search index deleted.")

    except Exception:
        print("No existing index to delete.")

    # Create a fresh index
    create_index()

    # Load all policies from Blob Storage
    upload_policies()

# =========================================================
# RUN THIS FILE DIRECTLY
# =========================================================

# This condition asks:
#
# "Was rag.py executed directly?"
#
# When we run:
#
# python -m app.rag
#
# Python answers YES.
#
# Therefore build_index() runs.
#
#
# But if agent.py does:
#
# from app.rag import retrieve_policy
#
# Python does NOT automatically rebuild the index.

if __name__ == "__main__":

    build_index()

'''  sample_policy = """
Policy Number: POL-99999
Policyholder: Test Person
Insurance Type: Auto
Policy Status: Active
Coverage Limit: $10,000
Deductible: $500

Coverage:
- Collision damage.
- Theft.

Exclusions:
- Intentional damage.
- Illegal racing.

Claim Requirements:
- Incident report.
- Repair estimate.
"""

sections = split_policy_into_sections(
    sample_policy
)

for section in sections:
    print("\n----------------")
    print(section["section"])
    print("----------------")
    print(section["content"]) '''
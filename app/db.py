import os
from dotenv import load_dotenv
import mssql_python

load_dotenv()

server = os.getenv("AZURE_SQL_SERVER")
database = os.getenv("AZURE_SQL_DATABASE")
username = os.getenv("AZURE_SQL_USERNAME")
password = os.getenv("AZURE_SQL_PASSWORD")


def get_connection():
    connection_string = (
        f"Server={server};"
        f"Database={database};"
        f"UID={username};"
        f"PWD={password};"
        f"Encrypt=yes;"
        f"TrustServerCertificate=no;"
    )

    return mssql_python.connect(
    connection_string,
    timeout=60
)


def get_policy_details(policy_number: str):

    conn = get_connection()
    cursor = conn.cursor()

    query = """
    SELECT
        p.policy_number,
        ph.name,
        ph.city,
        ph.risk_segment,
        p.insurance_type,
        p.policy_status,
        p.start_date,
        p.end_date,
        p.deductible,
        p.coverage_limit
    FROM Policies p
    JOIN PolicyHolders ph
        ON p.customer_id = ph.customer_id
    WHERE p.policy_number = ?
    """

    cursor.execute(
        query,
        (policy_number,)
    )

    row = cursor.fetchone()

    cursor.close()
    conn.close()

    if not row:
        return None

    return {
        "policy_number": row[0],
        "policyholder": row[1],
        "city": row[2],
        "risk_segment": row[3],
        "insurance_type": row[4],
        "policy_status": row[5],
        "start_date": str(row[6]),
        "end_date": str(row[7]),
        "deductible": float(row[8]),
        "coverage_limit": float(row[9]),
    }


if __name__ == "__main__":

    result = get_policy_details(
        "POL-30102"
    )

    print(result)

def get_claim_history(policy_number: str):

    conn = get_connection()
    cursor = conn.cursor()

    query = """
    SELECT
        claim_id,
        incident_date,
        claim_type,
        claim_amount,
        fraud_score,
        claim_status
    FROM Claims
    WHERE policy_number = ?
    ORDER BY incident_date DESC
    """

    cursor.execute(
        query,
        (policy_number,)
    )

    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    history = []

    for row in rows:
        history.append(
            {
                "claim_id": row[0],
                "incident_date": str(row[1]),
                "claim_type": row[2],
                "claim_amount": float(row[3]),
                "fraud_score": row[4],
                "claim_status": row[5],
            }
        )

    return history

if __name__ == "__main__":

    print("\nPOLICY DETAILS")
    print(get_policy_details("POL-50102"))

    print("\nCLAIM HISTORY")
    print(get_claim_history("POL-50102"))
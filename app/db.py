import os
import time

from dotenv import load_dotenv
import mssql_python


# =========================================================
# LOAD ENVIRONMENT VARIABLES
# =========================================================

load_dotenv()

server = os.getenv("AZURE_SQL_SERVER")
database = os.getenv("AZURE_SQL_DATABASE")
username = os.getenv("AZURE_SQL_USERNAME")
password = os.getenv("AZURE_SQL_PASSWORD")


# =========================================================
# BUILD SQL CONNECTION STRING
# =========================================================

connection_string = (
    f"Server={server};"
    f"Database={database};"
    f"UID={username};"
    f"PWD={password};"
    f"Encrypt=yes;"
    f"TrustServerCertificate=no;"
)


# =========================================================
# GET DATABASE CONNECTION
# =========================================================
#
# Azure SQL Serverless can pause when it has not been used
# for some time.
#
# The first connection may therefore fail while Azure is
# waking the database up.
#
# Instead of immediately failing the claim, retry the
# connection a few times.
# =========================================================

def get_connection():

    max_retries = 5

    for attempt in range(
        1,
        max_retries + 1
    ):

        try:

            print(
                f"Connecting to Azure SQL "
                f"(attempt {attempt}/{max_retries})..."
            )

            conn = mssql_python.connect(
                connection_string,
                timeout=60
            )

            print(
                "Azure SQL connection successful."
            )

            return conn


        except Exception as exc:

            print(
                f"Azure SQL connection attempt "
                f"{attempt} failed."
            )

            print(
                f"Error: {exc}"
            )


            # ---------------------------------------------
            # LAST ATTEMPT
            # ---------------------------------------------
            #
            # If we have already tried max_retries times,
            # raise the original error.
            #
            # This allows agent.py to catch it and handle
            # the failure safely.

            if attempt == max_retries:

                print(
                    "Maximum SQL connection retries reached."
                )

                raise


            # ---------------------------------------------
            # WAIT BEFORE TRYING AGAIN
            # ---------------------------------------------
            #
            # Increasing delay:
            #
            # Attempt 1 → wait 10 seconds
            # Attempt 2 → wait 20 seconds
            # Attempt 3 → wait 30 seconds
            # Attempt 4 → wait 40 seconds

            wait_seconds = attempt * 10

            print(
                f"Retrying Azure SQL connection "
                f"in {wait_seconds} seconds..."
            )

            time.sleep(
                wait_seconds
            )


# =========================================================
# GET POLICY DETAILS
# =========================================================

def get_policy_details(
    policy_number: str
):

    conn = None
    cursor = None

    try:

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
            (
                policy_number,
            )
        )


        row = cursor.fetchone()


        if not row:

            return None


        return {

            "policy_number":
                row[0],

            "policyholder":
                row[1],

            "city":
                row[2],

            "risk_segment":
                row[3],

            "insurance_type":
                row[4],

            "policy_status":
                row[5],

            "start_date":
                str(row[6]),

            "end_date":
                str(row[7]),

            "deductible":
                float(row[8]),

            "coverage_limit":
                float(row[9]),
        }


    finally:

        # Always close cursor and connection,
        # even if the SQL query fails.

        if cursor:

            cursor.close()


        if conn:

            conn.close()


# =========================================================
# GET PREVIOUS CLAIM HISTORY
# =========================================================

def get_claim_history(
    policy_number: str
):

    conn = None
    cursor = None

    try:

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
            (
                policy_number,
            )
        )


        rows = cursor.fetchall()


        history = []


        for row in rows:

            history.append(
                {
                    "claim_id":
                        row[0],

                    "incident_date":
                        str(row[1]),

                    "claim_type":
                        row[2],

                    "claim_amount":
                        float(row[3]),

                    "fraud_score":
                        row[4],

                    "claim_status":
                        row[5],
                }
            )


        return history


    finally:

        # Always clean up database resources.

        if cursor:

            cursor.close()


        if conn:

            conn.close()


# =========================================================
# LOCAL TEST
# =========================================================

if __name__ == "__main__":

    print(
        "\nPOLICY DETAILS"
    )

    print(
        get_policy_details(
            "POL-50102"
        )
    )


    print(
        "\nCLAIM HISTORY"
    )

    print(
        get_claim_history(
            "POL-50102"
        )
    )
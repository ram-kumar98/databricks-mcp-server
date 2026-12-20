
import os
from databricks import sql
from dotenv import load_dotenv

load_dotenv()


def get_connection():

    return sql.connect(
        server_hostname=os.environ["DATABRICKS_SERVER_HOSTNAME"],
        http_path=os.environ["DATABRICKS_HTTP_PATH"],
        access_token=os.environ["DATABRICKS_TOKEN"]
    )



def execute_query(query: str, max_rows: int = 500):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        try:
            cursor.execute(query)

            columns = [
                column[0]
                for column in cursor.description
            ]

            rows = cursor.fetchmany(max_rows)

            return [
                dict(zip(columns, row))
                for row in rows
            ]

        finally:
            cursor.close()

    finally:
        connection.close()



def list_catalogs():

    query = "SHOW CATALOGS"

    return execute_query(query)


def list_tables(catalog: str, schema: str):

    # Escape Databricks SQL identifiers.
    catalog = catalog.replace("`", "``")
    schema = schema.replace("`", "``")

    query = f"SHOW TABLES IN `{catalog}`.`{schema}`"

    return execute_query(query)


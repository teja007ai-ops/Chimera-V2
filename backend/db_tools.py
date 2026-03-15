import sqlite3

def get_champion_info(tenant_id: str) -> dict:
    conn = sqlite3.connect("chimera_v2.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT model_id, dataset_name, recall, f1
            FROM model_registry
            WHERE tenant_id = ? AND is_active = 1 AND is_deleted = 0
            ORDER BY recall DESC
            LIMIT 1
        """, (tenant_id,))
        row = cursor.fetchone()
        if not row:
            return {}
        return {
            "job_id": row["model_id"],   # alias so the rest of main.py works unchanged
            "dataset_name": row["dataset_name"],
            "recall": row["recall"],
            "f1": row["f1"]
        }
    finally:
        conn.close()

def get_recycle_bin_count() -> str:
    """Tool for the LLM to check how many models are soft-deleted."""
    conn = sqlite3.connect("chimera_v2.db")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM model_registry WHERE is_deleted = 1")
    count = cursor.fetchone()[0]
    conn.close()
    return f"There are currently {count} models in the recycle bin."
import psycopg
from psycopg_pool import AsyncConnectionPool
import logging
import os
import asyncio

logger = logging.getLogger(__name__)

db_pool = None

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "postgres")
POSTGRES_DB = os.getenv("POSTGRES_DB", "marketresearch")
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "password")


async def init_db_pool():

    global db_pool

    conninfo = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:5432/{POSTGRES_DB}"

    logger.info("Initializing database connection pool...")

    db_pool = AsyncConnectionPool(
        conninfo,
        min_size=1,
        max_size=10,
        timeout=30
    )

    await db_pool.open()


async def get_content(job_id: str):
    """Get data form teh db for the given job id"""
    
    try: 
        async with db_pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT url, content, status, scraped_at, error_message
                    FROM scraped_data
                    WHERE job_id = %s
                    ORDER BY scraped_at DESC;
                    """,
                    (job_id,)
                )

                rows = await cursor.fetchall()

        result = [
            {
                "url": row[0],
                "content": row[1],
                "status": row[2],
                "scraped_at": str(row[3]),
                "error_message": row[4],
            }
            for row in rows
        ]
    
        return {"job_id": job_id, "data": result}

    except Exception as e:
        logger.error(f"[DB ERROR] Failed to fetch content for job_id={job_id}: {e}")
        return {"status": "error", "message": str(e)}
    

async def get_summarized_content(job_id: str):
    """Get summarized data form teh db for the given job id"""
    
    try: 
        async with db_pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT url, summary, status, summarized_at, error_message
                    FROM summarized_data
                    WHERE job_id = %s
                    ORDER BY summarized_at DESC;
                    """,
                    (job_id,)
                )

                rows = await cursor.fetchall()

        result = [
            {
                "url": row[0],
                "summary": row[1],
                "status": row[2],
                "summarized_at": str(row[3]),
                "error_message": row[4],
            }
            for row in rows
        ]
    
        return {"job_id": job_id, "data": result}

    except Exception as e:
        logger.error(f"[DB ERROR] Failed to fetch content for job_id={job_id}: {e}")
        return {"status": "error", "message": str(e)}

        
async def store_summarized_content(job_id: str, url: str, summary: str):
    """Store summarized content back into the database."""
    try:
        async with db_pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    INSERT INTO summarized_data (job_id, url, summary, status, summarized_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    ON CONFLICT (job_id, url)
                    DO UPDATE
                    SET 
                        summary = EXCLUDED.summary,
                        status = 'success',
                        summarized_at = NOW();
                    """,
                    (job_id, url, summary, 'success')
                )
            await conn.commit()
        logger.info(f"[DB] Stored summarized content for job_id={job_id}, url={url}")
    except Exception as e:
        logger.error(f"[DB ERROR] Failed to store summarized content for job_id={job_id}, url={url}: {e}")  
            

async def store_final_report(job_id: str, report: str):
    """Store or update the final report in the database."""
    try:
        async with db_pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    INSERT INTO final_reports (job_id, report, created_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (job_id)
                    DO UPDATE SET
                        report = EXCLUDED.report,
                        updated_at = NOW();
                    """,
                    (job_id, report)
                )
            await conn.commit()
        logger.info(f"[DB] Stored final report for job_id={job_id}")
    except Exception as e:
        logger.error(f"[DB ERROR] Failed to store final report for job_id={job_id}: {e}")


async def get_final_report(job_id: str):
    """Get the final report for a given job_id."""
    try:
        async with db_pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT report, created_at, updated_at
                    FROM final_reports
                    WHERE job_id = %s;
                    """,
                    (job_id,)
                )
                row = await cursor.fetchone()

        if row:
            return {
                "status": "success",
                "job_id": job_id,
                "report": row[0],
                "created_at": str(row[1]),
                "updated_at": str(row[2]) if row[2] else None
            }
        else:
            return {
                "status": "not_found",
                "message": f"No report found for job_id={job_id}"
            }

    except Exception as e:
        logger.error(f"[DB ERROR] Failed to fetch final report for job_id={job_id}: {e}")
        return {"status": "error", "message": str(e)}



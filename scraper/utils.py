import httpx
import logging

logger = logging.getLogger(__name__)

FASTAPI_URL = "http://api:8000/job_status"  # change to service name if Docker

async def notify_check_endpoint(job_id: str):
    """Notify FastAPI that a job status update occurred."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(FASTAPI_URL, json={"job_id": job_id})
            try:
                data = response.json()
            except Exception:
                data = {"text": response.text}

            logger.info(f"[JOB {job_id}] /check response: {data}")
            return data
    except Exception as e:
        logger.error(f"[JOB {job_id}] Error calling /check: {e}")
        return {"status": "error", "error": str(e)}

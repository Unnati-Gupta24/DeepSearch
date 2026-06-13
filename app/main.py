from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uuid
import json
import redis.asyncio as redis
from producer import send_to_queue
from db_utils import init_db_pool, get_content, store_summarized_content, get_summarized_content, store_final_report, get_final_report
from ai_pipeline import group_summarizer, generate_final_report
from web_query import generate_search_queries
from browser_search import brave_search
from utils import send_to_scrape
import logging
import re

logger = logging.getLogger(__name__)

app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

redis_client = redis.from_url("redis://redis:6379/0", decode_responses=True)

class ScrapeRequest(BaseModel):
    urls: list[str]

class JobCheck(BaseModel):
    job_id: str

class Query(BaseModel):
    query: str


# Background task to run AI pipeline after response is sent
async def run_ai_pipeline(job_id: str):
    """Run the AI pipeline in the background after the response is sent"""
    try:
        logger.info("=" * 60)
        logger.info(f"[PIPELINE] Starting AI pipeline for job {job_id}")
        logger.info("=" * 60)

        # Mark pipeline as started in Redis (so you can check status later)
        await redis_client.hset(job_id, "pipeline_status", "running")

        # Get all scraped content from database
        db_data = await get_content(job_id)

        # Summarize each article using AI
        contents = await group_summarizer(db_data)

        # Store each summary in database
        for job_id_iter, url, summary in contents:
            await store_summarized_content(job_id_iter, url, summary)

        # Get all summaries from database
        summarized_data = await get_summarized_content(job_id)

        # Extract just the summary text
        list_to_summarize = [item["summary"] for item in summarized_data.get("data", []) if item["summary"]]

        # Generate final report from all summaries
        final_report = await generate_final_report(list_to_summarize)

        # Store final report in database
        await store_final_report(job_id, final_report)

        # Mark pipeline as completed in Redis
        await redis_client.hset(job_id, "pipeline_status", "completed")

        logger.info("=" * 60)
        logger.info(f"[PIPELINE] AI pipeline completed for job {job_id}")
        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"[PIPELINE ERROR] Failed for job {job_id}: {e}")
        # Mark pipeline as failed in Redis
        await redis_client.hset(job_id, "pipeline_status", f"error: {str(e)}")


@app.on_event("startup")
async def startup_event():
    await init_db_pool()
    logger.info("Db pool in fastapi initialized.")

@app.post("/startup")
async def start(request: Query):
    search_queries = generate_search_queries(request.query)

    urls_to_scrape = []

    for query in search_queries:
        urls = brave_search(query)
        urls_to_scrape.extend(urls)

    scrape_response = await send_to_scrape(urls_to_scrape)

    return {
        "status": "success",
        "scrape_job": scrape_response
    }


@app.post("/scrape")
async def create_scrape_job(request: ScrapeRequest):
    job_id = str(uuid.uuid4())
    total_urls = len(request.urls)

    # Store job metadata in Redis
    await redis_client.hset(job_id, mapping={
        "total_urls": str(total_urls),
        "completed": 0
    })

    for idx, url in enumerate(request.urls):
        message = {
            "job_id": job_id,
            "url": url,
            "index": idx
        }
        await send_to_queue(json.dumps(message))

    return {
        "job_id": job_id,
        "message": f"{total_urls} URLs queued for scraping"
    }


# @app.post("/trigger_pipeline")
# async def trigger_pipeline(request: JobCheck, background_tasks: BackgroundTasks):
#     """Manually trigger or re-run the AI pipeline for a job"""
#     job_id = request.job_id

#     logger.info(f"Manual pipeline trigger requested for job {job_id}")

#     # Reset pipeline status and trigger
#     await redis_client.hset(job_id, "pipeline_status", "pending")
#     background_tasks.add_task(run_ai_pipeline, job_id)

#     return {
#         "status": "success",
#         "message": f"AI pipeline triggered for job {job_id}"
#     }


@app.post("/job_status")
async def check_job_status(request: JobCheck, background_tasks: BackgroundTasks):
    """Check if a given job has completed all its URLs."""
    job_id = request.job_id
    redis_data = await redis_client.hgetall(job_id)

    if not redis_data:
        return {"status": "error", "message": f"No job found with ID {job_id}"}

    total_urls = int(redis_data.get("total_urls", 0))
    completed_urls = int(redis_data.get("completed", 0))

    if total_urls and total_urls == completed_urls:
        # Check if pipeline already ran
        pipeline_status = redis_data.get("pipeline_status")

        if not pipeline_status or pipeline_status == "pending":
            logger.info("=" * 60)
            logger.info(f"JOB COMPLETED! Triggering AI pipeline for {job_id}")
            logger.info("=" * 60)

            # Add the AI pipeline to background tasks
            # This returns the response IMMEDIATELY, then runs the pipeline
            background_tasks.add_task(run_ai_pipeline, job_id)

            return {
                "status": "completed",
                "message": f"All {total_urls} URLs scraped. AI pipeline started.",
                "pipeline_status": "started"
            }
        elif pipeline_status == "running":
            return {
                "status": "completed",
                "message": f"All {total_urls} URLs scraped. AI pipeline is running.",
                "pipeline_status": "running"
            }
        elif pipeline_status == "completed":
            return {
                "status": "completed",
                "message": f"All {total_urls} URLs scraped. AI pipeline completed.",
                "pipeline_status": "completed"
            }
        else:  # error case
            return {
                "status": "completed",
                "message": f"All {total_urls} URLs scraped. AI pipeline failed.",
                "pipeline_status": pipeline_status
            }
    else:
        logger.info("NOOOOOOOOOOOOOOOOOOOOOOOOOOO")
        logger.debug(f"Job in progress: {completed_urls}/{total_urls}")
        return {
            "status": "in_progress",
            "message": f"{completed_urls} out of {total_urls} URLs scraped."
        }


@app.get("/report/{job_id}")
async def get_report(job_id: str):
    """Get the final report and current status for a job."""
    # Get Redis status
    redis_data = await redis_client.hgetall(job_id)

    if not redis_data:
        return {"status": "error", "message": f"No job found with ID {job_id}"}

    total_urls = int(redis_data.get("total_urls", 0))
    completed_urls = int(redis_data.get("completed", 0))
    pipeline_status = redis_data.get("pipeline_status", "pending")

    # Try to get the final report from database
    report_data = await get_final_report(job_id)

    response = {
        "job_id": job_id,
        "total_urls": total_urls,
        "completed_urls": completed_urls,
        "scraping_complete": total_urls > 0 and total_urls == completed_urls,
        "pipeline_status": pipeline_status,
    }

    # Add report if available
    if report_data.get("status") == "success":
        response["report"] = report_data["report"]
        response["report_created_at"] = report_data["created_at"]
        response["status"] = "completed"
    elif pipeline_status == "completed":
        # Report should exist but doesn't - error state
        response["status"] = "error"
        response["message"] = "Pipeline completed but report not found"
    elif pipeline_status == "running":
        response["status"] = "processing"
        response["message"] = "AI pipeline is generating your report..."
    elif total_urls == completed_urls:
        response["status"] = "processing"
        response["message"] = "Scraping complete, starting AI analysis..."
    else:
        response["status"] = "scraping"
        response["message"] = f"Scraping in progress: {completed_urls}/{total_urls} URLs"

    return response


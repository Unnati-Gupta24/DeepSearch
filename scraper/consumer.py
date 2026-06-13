import asyncio
import pika
import json
import os
import time
import logging
from threading import Thread
from playwright.async_api import async_playwright
import psycopg
from psycopg_pool import AsyncConnectionPool
import redis.asyncio as redis
from utils import notify_check_endpoint

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# CONFIGURATIONS

RABBIT_HOST = os.getenv("RABBIT_HOST", "rabbitmq")
QUEUE_NAME = "scrape_tasks"
MAX_CONCURRENT_TASKS = 10

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "postgres")
POSTGRES_DB = os.getenv("POSTGRES_DB", "marketresearch")
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "password")

async_queue = asyncio.Queue()

db_pool = None

redis_client = None


def connect_to_rabbitmq(max_retries=10, delay=5):
    """Keep retrying RabbitMQ connection until it's ready."""
    for i in range(max_retries):
        try:
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host=RABBIT_HOST)
            )
            logger.info("Connected to RabbitMQ")
            return connection
        except pika.exceptions.AMQPConnectionError:
            logger.warning(f"RabbitMQ not ready yet... retrying ({i+1}/{max_retries})")
            time.sleep(delay)
    raise Exception("Could not connect to RabbitMQ after multiple retries")

def rabbitmq_consumer(loop):
    """Run RabbitMQ consumer in a separate thread. """

    connection = connect_to_rabbitmq()
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)

    def callback(ch, method, properties, body):
        try:
            message = json.loads(body)
            logger.info(f"Received message from RabbitMQ: {message}")
            asyncio.run_coroutine_threadsafe(async_queue.put(message), loop)
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            logger.error(f"Error handling RabbitMQ message: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    channel.basic_qos(prefetch_count=MAX_CONCURRENT_TASKS)
    channel.basic_consume(queue=QUEUE_NAME, on_message_callback=callback)
    logger.info("Started RabbitMQ consumer thread.")
    channel.start_consuming()


async def scrape_page(browser, message):
    """Scrape a single URL in a new tab."""

    url = message["url"]
    job_id = message["job_id"]
    logger.info(f"[JOB {job_id}] Starting scrape for {url}")

    page = await browser.new_page()
    try:
        await page.goto(url, timeout=30000)
        content = await page.inner_text("body")
        logger.info("=" * 67)
        logger.info(content[:50])  # Print first 500 characters of the page content
        logger.info("=" * 67)
        logger.info(f"[JOB {job_id}] Scraped {url}")

        try:
            async with db_pool.connection() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO scraped_data (job_id, url, content, status)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT ( job_id, url )
                         DO UPDATE SET 
                            content = EXCLUDED.content,
                            scraped_at = NOW(),
                            status = EXCLUDED.status
                        """,
                        (job_id, url, content, 'success')
                    )
                await conn.commit()
            logger.info(f"[JOB {job_id}] Stored scraped data for {url} in database")

            await redis_client.hincrby(job_id, "completed", 1)
            logger.info(f"[JOB {job_id}] Redis counter incremented : Completed url")

            await notify_check_endpoint(job_id)
        
        except Exception as db_e:
            logger.error(f"[JOB {job_id}] Database error for {url}: {db_e}")
                        
    except Exception as e:
        logger.error(f"[JOB {job_id}] Error scraping {url}: {e}")

        try:
            async with db_pool.connection() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO scraped_data (job_id, url, error_message, status)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT ( job_id, url )
                         DO UPDATE SET 
                            content = EXCLUDED.content,
                            scraped_at = NOW(),
                            status = EXCLUDED.status
                        """,
                        (job_id, url, str(e), 'failed')
                    )
                await conn.commit()

            await redis_client.hincrby(job_id, "completed", 1)
            logger.info(f"[JOB {job_id}] Redis counter incremented : Failed url")

            await notify_check_endpoint(job_id)

        except Exception as db_e:
            logger.error(f"[JOB {job_id}] Database error recording failure for {url}")
    finally:
        await page.close()


async def scrape_manager():
    """Manage concurrency and keep browser open."""

    await init_db_pool()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        logger.info("Browser launched and ready.")

        sem = asyncio.Semaphore(MAX_CONCURRENT_TASKS)

        async def worker():
            while True:
                message = await async_queue.get()
                async with sem:
                    await scrape_page(browser, message)
                    async_queue.task_done()

        # Create worker pool
        workers = [asyncio.create_task(worker()) for _ in range(MAX_CONCURRENT_TASKS)]

        # await async_queue.join()
        # for w in workers:
        #     w.cancel()

        # await browser.close()

        try:
            while True:
                await asyncio.sleep(10)
        except asyncio.CancelledError:
            logger.info("Shutting down scrape manager...")
        finally:
            for w in workers:
                w.cancel()
            await browser.close()

            if db_pool:
                await db_pool.close()
                logger.info("Database connection pool closed.")

async def init_db_pool():

    global db_pool, redis_client

    conninfo = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:5432/{POSTGRES_DB}"

    logger.info("INitializing database connection pool...")

    db_pool = AsyncConnectionPool(
        conninfo=conninfo,
        min_size=1,
        max_size=10,
        timeout=30
    )

    redis_client = redis.Redis(host="redis", port=6379, db=0)

    await db_pool.open()

    logger.info("Database and Redis connections initialized.")
        
def start_consumer():
    """Start both RabbitMQ anbd Playwright together."""
    
    #Create a new event loop for the main thread
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Start RabbitMQ consumer in a separate thread
    rabbitmq_thread = Thread(target=rabbitmq_consumer, args=(loop,), daemon=True)
    rabbitmq_thread.start()

    time.sleep(5)  # Give some time for RabbitMQ connection to establish

    # Start the scraper worker
    loop.run_until_complete(scrape_manager())


if __name__ == "__main__":
    try:
        start_consumer()
    except KeyboardInterrupt:
        logger.info("Shut down by user")
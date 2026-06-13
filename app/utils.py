import aiohttp
import json

async def send_to_scrape(urls: list[str], base_url: str = "http://api:8000"):
    """
    Send a list of URLs to the FastAPI /scrape endpoint asynchronously.
    Returns the JSON response from the API.
    """
    endpoint = f"{base_url}/scrape"
    payload = {"urls": urls}

    async with aiohttp.ClientSession() as session:
        async with session.post(endpoint, json=payload) as response:
            if response.status != 200:
                error_text = await response.text()
                raise Exception(f"Scrape request failed: {error_text}")
            
            return await response.json()
        

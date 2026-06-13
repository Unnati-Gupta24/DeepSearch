import aio_pika

async def send_to_queue(message: str):
    # Connect to RabbitMQ (robust = auto-reconnects if dropped)
    connection = await aio_pika.connect_robust("amqp://guest:guest@rabbitmq/")
    
    async with connection:
        channel = await connection.channel()
        await channel.declare_queue("scrape_tasks", durable=True)

        # Publish message to the default exchange
        await channel.default_exchange.publish(
            aio_pika.Message(body=message.encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
            routing_key="scrape_tasks",
        )

from __future__ import annotations

import logging
import os


LOGGER = logging.getLogger("earthquake_stream")


def main() -> None:
    import psycopg
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    from pyspark.sql.types import (
        BooleanType,
        DoubleType,
        LongType,
        StringType,
        StructField,
        StructType,
    )

    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    kafka_servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    topic = os.environ.get("KAFKA_TOPIC", "usgs.earthquakes.raw")
    checkpoint_root = os.environ.get(
        "STREAM_CHECKPOINT_PATH", "/opt/spark/checkpoints"
    )
    dlq_root = os.environ.get("STREAM_DLQ_PATH", "/opt/spark/dlq")
    jdbc_url = (
        f"jdbc:postgresql://{os.environ.get('PGHOST', 'postgres-streaming')}:"
        f"{os.environ.get('PGPORT', '5432')}/"
        f"{os.environ.get('PGDATABASE', 'earthquake_stream')}"
    )
    jdbc_properties = {
        "user": os.environ.get("PGUSER", "streaming_writer"),
        "password": os.environ["PGPASSWORD"],
        "driver": "org.postgresql.Driver",
    }

    message_schema = StructType(
        [
            StructField("event_id", StringType(), True),
            StructField("origin_time_ms", LongType(), True),
            StructField("updated_time_ms", LongType(), True),
            StructField("ingested_at_ms", LongType(), True),
            StructField("magnitude", DoubleType(), True),
            StructField("depth_km", DoubleType(), True),
            StructField("latitude", DoubleType(), True),
            StructField("longitude", DoubleType(), True),
            StructField("place", StringType(), True),
            StructField("source", StringType(), True),
            StructField("is_synthetic", BooleanType(), True),
        ]
    )
    spark = (
        SparkSession.builder.appName("earthquake-kafka-structured-streaming")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    kafka_messages = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", kafka_servers)
        .option("subscribe", topic)
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", "500")
        .load()
    )
    parsed = kafka_messages.select(
        F.col("key").cast("string").alias("message_key"),
        F.col("value").cast("string").alias("raw_json"),
        "topic",
        "partition",
        "offset",
        F.from_json(F.col("value").cast("string"), message_schema).alias("event"),
    ).select("message_key", "raw_json", "topic", "partition", "offset", "event.*")

    valid_condition = F.coalesce(
        (
            F.col("event_id").isNotNull()
            & (F.trim(F.col("event_id")) != "")
            & (F.col("message_key") == F.col("event_id"))
            & F.col("origin_time_ms").isNotNull()
            & (F.col("origin_time_ms") > 0)
            & F.col("updated_time_ms").isNotNull()
            & (F.col("updated_time_ms") > 0)
            & F.col("ingested_at_ms").isNotNull()
            & (F.col("ingested_at_ms") > 0)
            & F.col("latitude").between(-90, 90)
            & F.col("longitude").between(-180, 180)
            & F.col("source").isNotNull()
            & (F.trim(F.col("source")) != "")
            & F.col("is_synthetic").isNotNull()
            & (F.col("magnitude").isNull() | ~F.isnan("magnitude"))
            & (F.col("depth_km").isNull() | ~F.isnan("depth_km"))
        ),
        F.lit(False),
    )
    valid_events = parsed.where(valid_condition).select(
        "event_id",
        F.timestamp_seconds(
            F.col("origin_time_ms").cast("double") / F.lit(1000)
        ).alias("origin_time_utc"),
        F.timestamp_seconds(
            F.col("updated_time_ms").cast("double") / F.lit(1000)
        ).alias("source_updated_at_utc"),
        F.timestamp_seconds(
            F.col("ingested_at_ms").cast("double") / F.lit(1000)
        ).alias("ingested_at_utc"),
        "magnitude",
        "depth_km",
        "latitude",
        "longitude",
        "place",
        "source",
        "is_synthetic",
    )
    invalid_events = (
        parsed.where(~valid_condition)
        .select(
            "raw_json",
            "topic",
            "partition",
            "offset",
            F.current_timestamp().alias("received_at_utc"),
            F.when(F.col("raw_json").isNull(), "null_kafka_value")
            .when(F.col("event_id").isNull(), "invalid_json_or_missing_event_id")
            .when(
                F.col("message_key").isNull()
                | (F.col("message_key") != F.col("event_id")),
                "message_key_does_not_match_event_id",
            )
            .when(
                F.col("latitude").isNull()
                | ~F.col("latitude").between(-90, 90)
                | F.col("longitude").isNull()
                | ~F.col("longitude").between(-180, 180),
                "invalid_coordinates",
            )
            .otherwise("invalid_event_fields")
            .alias("error_reason"),
        )
    )
    deduplicated_events = (
        valid_events.withWatermark("source_updated_at_utc", "7 days")
        .dropDuplicates(["event_id", "source_updated_at_utc"])
    )

    def persist_microbatch(batch_df, batch_id: int) -> None:
        if not batch_df.take(1):
            return

        staging_df = batch_df.withColumn("spark_batch_id", F.lit(batch_id)).select(
            "spark_batch_id",
            "event_id",
            "origin_time_utc",
            "source_updated_at_utc",
            "ingested_at_utc",
            "magnitude",
            "depth_km",
            "latitude",
            "longitude",
            "place",
            "source",
            "is_synthetic",
        )
        staging_df.write.mode("append").jdbc(
            jdbc_url,
            "streaming.event_ingest_staging",
            properties=jdbc_properties,
        )

        connection_settings = {
            "host": os.environ.get("PGHOST", "postgres-streaming"),
            "port": int(os.environ.get("PGPORT", "5432")),
            "dbname": os.environ.get("PGDATABASE", "earthquake_stream"),
            "user": jdbc_properties["user"],
            "password": jdbc_properties["password"],
        }
        with psycopg.connect(**connection_settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO streaming.earthquake_events_live (
                        event_id, origin_time_utc, source_updated_at_utc,
                        ingested_at_utc, magnitude, depth_km, latitude,
                        longitude, place, source, is_synthetic
                    )
                    SELECT DISTINCT ON (event_id)
                        event_id, origin_time_utc, source_updated_at_utc,
                        ingested_at_utc, magnitude, depth_km, latitude,
                        longitude, place, source, is_synthetic
                    FROM streaming.event_ingest_staging
                    WHERE spark_batch_id = %s
                    ORDER BY event_id, source_updated_at_utc DESC,
                        ingested_at_utc DESC
                    ON CONFLICT (event_id) DO UPDATE SET
                        origin_time_utc = EXCLUDED.origin_time_utc,
                        source_updated_at_utc = EXCLUDED.source_updated_at_utc,
                        ingested_at_utc = EXCLUDED.ingested_at_utc,
                        magnitude = EXCLUDED.magnitude,
                        depth_km = EXCLUDED.depth_km,
                        latitude = EXCLUDED.latitude,
                        longitude = EXCLUDED.longitude,
                        place = EXCLUDED.place,
                        source = EXCLUDED.source,
                        is_synthetic = EXCLUDED.is_synthetic
                    WHERE EXCLUDED.source_updated_at_utc
                        >= earthquake_events_live.source_updated_at_utc
                    """,
                    (batch_id,),
                )
                merged_count = cursor.rowcount
                cursor.execute(
                    """
                    DELETE FROM streaming.event_ingest_staging
                    WHERE spark_batch_id = %s
                    """,
                    (batch_id,),
                )
        LOGGER.info(
            "Committed Spark batch_id=%d merged_rows=%d", batch_id, merged_count
        )

    valid_query = (
        deduplicated_events.writeStream.foreachBatch(persist_microbatch)
        .option("checkpointLocation", f"{checkpoint_root}/valid-events")
        .trigger(processingTime="5 seconds")
        .start()
    )
    invalid_query = (
        invalid_events.writeStream.format("parquet")
        .outputMode("append")
        .option("path", f"{dlq_root}/invalid-events")
        .option("checkpointLocation", f"{checkpoint_root}/invalid-events")
        .trigger(processingTime="5 seconds")
        .start()
    )
    LOGGER.info(
        "Structured Streaming started: topic=%s valid_query=%s invalid_query=%s",
        topic,
        valid_query.id,
        invalid_query.id,
    )

    try:
        spark.streams.awaitAnyTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

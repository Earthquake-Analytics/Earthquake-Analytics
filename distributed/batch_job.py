from __future__ import annotations

import logging
import os
from collections.abc import Mapping, Sequence


LOGGER = logging.getLogger("distributed_batch")
INPUT_CSV = "/data/processed/usgs_earthquakes_cleaned.csv"
REFERENCE_DIR = "/data/olap_exports"
LAKEHOUSE_DIR = os.environ.get("SPARK_LAKEHOUSE_PATH", "/lake/distributed")


def assert_reference_parity(
    actual: object,
    expected: object,
    *,
    keys: Sequence[str],
    tolerances: Mapping[str, float],
    label: str,
) -> None:
    from pyspark.sql import functions as F

    actual_columns = [F.col(name).alias(f"actual_{name}") for name in tolerances]
    expected_columns = [F.col(name).alias(f"expected_{name}") for name in tolerances]
    actual_projection = actual.select(
        *[F.col(name) for name in keys],
        *actual_columns,
        F.lit(1).alias("_actual_present"),
    )
    expected_projection = expected.select(
        *[F.col(name) for name in keys],
        *expected_columns,
        F.lit(1).alias("_expected_present"),
    )
    joined = actual_projection.join(expected_projection, on=list(keys), how="full_outer")

    mismatch = F.col("_actual_present").isNull() | F.col("_expected_present").isNull()
    for metric, tolerance in tolerances.items():
        actual_value = F.col(f"actual_{metric}")
        expected_value = F.col(f"expected_{metric}")
        mismatch = mismatch | (
            (actual_value.isNull() != expected_value.isNull())
            | (
                actual_value.isNotNull()
                & expected_value.isNotNull()
                & (F.abs(actual_value - expected_value) > tolerance)
            )
        )

    mismatch_count = joined.where(mismatch).count()
    if mismatch_count:
        raise ValueError(f"{label} differs from its OLAP reference in {mismatch_count} groups")

    LOGGER.info("%s parity PASS", label)


def main() -> None:
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    spark = (
        SparkSession.builder.appName("earthquake-distributed-batch")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    try:
        source = (
            spark.read.option("header", "true")
            .option("inferSchema", "false")
            .option("mode", "FAILFAST")
            .csv(INPUT_CSV)
        )
        required_columns = {
            "id",
            "time",
            "latitude",
            "longitude",
            "depth",
            "mag",
            "RegionGroup",
            "IsStrongEvent",
            "IsSignificantEvent",
            "IsShallow",
        }
        missing_columns = required_columns.difference(source.columns)
        if missing_columns:
            raise ValueError(
                f"Cleaned dataset is missing required columns: {sorted(missing_columns)}"
            )

        typed = source.select(
            F.trim(F.col("id")).alias("event_id"),
            F.to_timestamp("time").alias("origin_time_utc"),
            F.col("latitude").cast("double").alias("latitude"),
            F.col("longitude").cast("double").alias("longitude"),
            F.col("depth").cast("double").alias("depth_km"),
            F.col("mag").cast("double").alias("magnitude"),
            F.trim(F.col("RegionGroup")).alias("region_group"),
            F.lower(F.trim(F.col("IsStrongEvent"))).alias("_strong"),
            F.lower(F.trim(F.col("IsSignificantEvent"))).alias("_significant"),
            F.lower(F.trim(F.col("IsShallow"))).alias("_shallow"),
        )
        source_count = typed.count()
        unique_id_count = typed.select("event_id").distinct().count()
        invalid_count = typed.where(
            F.col("event_id").isNull()
            | (F.col("event_id") == "")
            | F.col("origin_time_utc").isNull()
            | F.col("region_group").isNull()
            | (F.col("region_group") == "")
            | F.col("latitude").isNull()
            | F.col("longitude").isNull()
            | ~F.col("latitude").between(-90, 90)
            | ~F.col("longitude").between(-180, 180)
            | ~F.col("_strong").isin("true", "false")
            | ~F.col("_significant").isin("true", "false")
            | ~F.col("_shallow").isin("true", "false")
        ).count()
        if source_count == 0:
            raise ValueError("Cleaned dataset is empty")
        if unique_id_count != source_count:
            raise ValueError(
                f"Expected unique USGS event IDs; rows={source_count}, "
                f"distinct_ids={unique_id_count}"
            )
        if invalid_count:
            raise ValueError(f"Cleaned dataset contains {invalid_count} invalid required rows")

        prepared = (
            typed.withColumn("event_year_utc", F.year("origin_time_utc"))
            .withColumn("event_month_utc", F.month("origin_time_utc"))
            .withColumn("utc_date", F.date_format("origin_time_utc", "yyyy-MM-dd"))
            .withColumn("strong_flag", (F.col("_strong") == "true").cast("integer"))
            .withColumn(
                "significant_flag", (F.col("_significant") == "true").cast("integer")
            )
            .withColumn("shallow_flag", (F.col("_shallow") == "true").cast("integer"))
        )

        yearly = prepared.groupBy("event_year_utc").agg(
            F.count("*").alias("event_count"),
            F.sum("strong_flag").alias("strong_event_count"),
            F.sum("significant_flag").alias("significant_event_count"),
            F.sum("shallow_flag").alias("shallow_event_count"),
            F.avg("magnitude").alias("average_magnitude"),
            F.max("magnitude").alias("maximum_magnitude"),
            F.avg("depth_km").alias("average_depth_km"),
        )
        annual_reference = (
            spark.read.option("header", "true")
            .option("inferSchema", "true")
            .csv(f"{REFERENCE_DIR}/annual_trends.csv")
        )
        assert_reference_parity(
            yearly,
            annual_reference,
            keys=("event_year_utc",),
            tolerances={
                "event_count": 0,
                "strong_event_count": 0,
                "significant_event_count": 0,
                "shallow_event_count": 0,
                "average_magnitude": 0.000051,
                "maximum_magnitude": 0.0000001,
                "average_depth_km": 0.00051,
            },
            label="Annual summary",
        )

        region_daily = prepared.groupBy(
            "utc_date", "event_year_utc", "event_month_utc", "region_group"
        ).agg(
            F.count("*").alias("event_count"),
            F.sum("strong_flag").alias("strong_event_count"),
            F.sum("significant_flag").alias("significant_event_count"),
            F.sum("shallow_flag").alias("shallow_event_count"),
            F.avg("magnitude").alias("average_magnitude"),
            F.min("magnitude").alias("minimum_magnitude"),
            F.max("magnitude").alias("maximum_magnitude"),
        )
        daily_reference = (
            spark.read.option("header", "true")
            .option("inferSchema", "true")
            .csv(f"{REFERENCE_DIR}/region_daily_counts.csv")
            .withColumn(
                "utc_date", F.date_format(F.to_date("utc_date"), "yyyy-MM-dd")
            )
        )
        assert_reference_parity(
            region_daily,
            daily_reference,
            keys=("utc_date", "event_year_utc", "event_month_utc", "region_group"),
            tolerances={
                "event_count": 0,
                "strong_event_count": 0,
                "significant_event_count": 0,
                "shallow_event_count": 0,
                "average_magnitude": 0.000051,
                "minimum_magnitude": 0.0000001,
                "maximum_magnitude": 0.0000001,
            },
            label="Region-daily summary",
        )

        monthly_region = prepared.groupBy(
            "event_year_utc", "event_month_utc", "region_group"
        ).agg(
            F.count("*").alias("event_count"),
            F.avg("magnitude").alias("average_magnitude"),
            F.avg("depth_km").alias("average_depth_km"),
        )

        output_frames = (
            (yearly, "yearly_summary"),
            (monthly_region, "monthly_region_summary"),
            (region_daily, "region_daily_summary"),
        )
        output_counts = {}
        for frame, name in output_frames:
            expected_count = frame.count()
            output_counts[name] = expected_count
            output_path = f"{LAKEHOUSE_DIR}/{name}"
            (
                frame.write.mode("overwrite")
                .partitionBy("event_year_utc")
                .parquet(output_path)
            )
            actual_count = spark.read.parquet(output_path).count()
            if actual_count != expected_count:
                raise ValueError(
                    f"Parquet read-back failed for {name}: "
                    f"expected {expected_count}, got {actual_count}"
                )
            LOGGER.info(
                "Parquet read-back PASS: %s rows=%d path=%s",
                name,
                actual_count,
                output_path,
            )

        LOGGER.info(
            "Spark batch complete: source_rows=%d unique_event_ids=%d "
            "year_groups=%d monthly_region_groups=%d region_daily_groups=%d",
            source_count,
            unique_id_count,
            output_counts["yearly_summary"],
            output_counts["monthly_region_summary"],
            output_counts["region_daily_summary"],
        )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

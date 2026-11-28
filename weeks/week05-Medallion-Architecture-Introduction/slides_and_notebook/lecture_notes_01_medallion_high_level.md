# Medallion Architecture

## 1. Introduction

The Medallion Architecture organizes data warehousing into three progressive layers:

* **Bronze**, 
* **Silver**, 
* **Gold**

to incrementally improve data quality, structure, and reliability.

![](../images/building-data-pipelines.png)

Originally popularized by Databricks, this multi-hop design pattern bridges the gap between flexible data lakes and structured enterprise data warehouses. 

Instead of forcing rigid schemas upon ingestion (schema-on-write), data lands in its raw state and moves through controlled transformation gates. 

## 2. The Three Core Layers


### 2.1. Bronze Layer (Raw Ingestion & History)

• **Purpose**. Serves as an immutable, append-only historical archive of raw source data. 

• **Characteristics**. Data is stored in its native format (e.g., JSON, CSV, Parquet, Kafka streams) alongside ingestion metadata such as timestamps and source file names. 

• **Data Warehousing Role**. Replaces traditional staging areas while preserving complete data lineage. If downstream transformation logic breaks or business rules change, teams can reprocess data directly from Bronze without re-extracting from operational source systems. 

### 2.2. Silver Layer (Cleansed & Conformed)

• **Purpose**. Provides a validated, deduplicated, and standardized enterprise-wide view of core business entities. 

• **Characteristics**. Transformations enforce schemas, cast data types, handle missing or null values, normalize formats, and quarantine corrupt records. Datasets from disparate sources are matched, merged, and joined. 

• **Data Warehousing Role**. Aligns closely with Bill Inmon’s normalized Enterprise Data Warehouse (EDW) or a Data Vault model. It acts as the single source of truth for ad-hoc exploration, data science feature engineering, and downstream reporting. 

### 2.3. Gold Layer (Curated & Business-Ready)

• **Purpose**. Delivers highly refined, aggregated, and domain-specific datasets optimized for end-user consumption.

• **Characteristics**. Data is heavily denormalized and structured for fast read performance using Towards Data Science implementation patterns. Complex business rules, key performance indicators (KPIs), and roll-up metrics are pre-calculated here.

• **Data Warehousing Role**. Directly maps to Ralph Kimball’s dimensional modeling (Star and Snowflake schemas) and subject-oriented Data Marts. Business Intelligence (BI) tools, executive dashboards, and machine learning models query this layer directly. 

## 3. Comparison: Traditional Data Warehouse vs. Medallion Architecture


| Dimension | Traditional Data Warehouse vs. Medallion Architecture (Lakehouse) |
|---|---|
| Ingestion Pattern | **Traditional:** ETL (Extract, Transform, Load) before storage.<br>**Medallion:** ELT (Extract, Load, Transform) incrementally across tiers. |
| Schema Enforcement | **Traditional:** Strict Schema-on-Write at ingestion.<br>**Medallion:** Schema-on-Read in Bronze; enforced in Silver/Gold. |
| Data Types | **Traditional:** Primarily structured, relational tables.<br>**Medallion:** Unstructured, semi-structured, and structured data. |
| Reproducibility | **Traditional:** Difficult; raw source data is typically discarded post-load.<br>**Medallion:** High; Bronze retains full history with ACID time-travel. |
| Workload Support | **Traditional:** BI reporting and SQL analytics.<br>**Medallion:** BI reporting, streaming, data science, and AI/ML. |

## 4. Key Architectural Benefits & Trade-offs

• **Modular Debugging**. Breaking pipelines into discrete stages makes isolating data quality bugs faster than troubleshooting monolithic ETL scripts.

• **Granular Governance**. Security teams can lock down raw PII in the Bronze layer while granting broader analyst access to masked or aggregated tables in Silver and Gold.

• **Storage & Latency Trade-offs**. Persisting copies of data across three tiers increases storage footprint and adds pipeline hop latency compared to direct-to-warehouse ingestion, requiring disciplined retention policies and incremental processing (e.g., via Delta Lake, Apache Iceberg, or dbt). 

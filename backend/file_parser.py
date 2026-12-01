import pandas as pd
from io import BytesIO
from typing import Dict, List, Any, Tuple
import json
import logging
import math

logger = logging.getLogger(__name__)


def to_json_safe(value: Any) -> Any:
    """Convert numpy/pandas scalars to JSON types; NaN and infinity become None."""
    if isinstance(value, dict):
        return {str(k): to_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json_safe(v) for v in value]
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    try:
        json.dumps(value)
    except TypeError:
        return str(value)
    return value


class FileParser:
    @staticmethod
    def parse_csv(file_data: BytesIO) -> pd.DataFrame:
        file_data.seek(0)
        df = pd.read_csv(file_data)
        return df

    @staticmethod
    def parse_xlsx(file_data: BytesIO) -> pd.DataFrame:
        file_data.seek(0)
        df = pd.read_excel(file_data, engine='openpyxl')
        return df

    @staticmethod
    def parse_xls(file_data: BytesIO) -> pd.DataFrame:
        file_data.seek(0)
        df = pd.read_excel(file_data, engine='xlrd')
        return df

    @classmethod
    def parse_file(cls, file_data: BytesIO, file_name: str) -> pd.DataFrame:
        file_ext = file_name.split('.')[-1].lower()

        if file_ext == 'csv':
            return cls.parse_csv(file_data)
        elif file_ext == 'xlsx':
            return cls.parse_xlsx(file_data)
        elif file_ext == 'xls':
            return cls.parse_xls(file_data)
        else:
            raise ValueError(f"Unsupported file type: {file_ext}")


class DataProfiler:
    @staticmethod
    def profile_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
        profile = {
            "total_rows": len(df),
            "total_columns": len(df.columns),
            "columns": [],
            "missing_values": {},
            "duplicates": {
                "count": df.duplicated().sum(),
                "percentage": (df.duplicated().sum() / len(df) * 100) if len(df) > 0 else 0,
            },
        }

        for col in df.columns:
            col_profile = {
                "name": col,
                "type": str(df[col].dtype),
                "non_null_count": df[col].notna().sum(),
                "null_count": df[col].isna().sum(),
                "null_percentage": (df[col].isna().sum() / len(df) * 100) if len(df) > 0 else 0,
                "unique_count": df[col].nunique(),
            }

            if pd.api.types.is_numeric_dtype(df[col]):
                col_profile.update({
                    "min": float(df[col].min()) if df[col].notna().any() else None,
                    "max": float(df[col].max()) if df[col].notna().any() else None,
                    "mean": float(df[col].mean()) if df[col].notna().any() else None,
                    "median": float(df[col].median()) if df[col].notna().any() else None,
                    "std": float(df[col].std()) if df[col].notna().any() else None,
                })
            elif pd.api.types.is_datetime64_any_dtype(df[col]):
                col_profile.update({
                    "min_date": str(df[col].min()) if df[col].notna().any() else None,
                    "max_date": str(df[col].max()) if df[col].notna().any() else None,
                })
            else:
                col_profile["top_values"] = df[col].value_counts().head(5).to_dict()

            profile["columns"].append(col_profile)
            profile["missing_values"][col] = {
                "count": df[col].isna().sum(),
                "percentage": (df[col].isna().sum() / len(df) * 100) if len(df) > 0 else 0,
            }

        return to_json_safe(profile)

    @staticmethod
    def detect_data_quality_issues(df: pd.DataFrame) -> List[Dict[str, Any]]:
        issues = []

        # Check for missing values
        for col in df.columns:
            missing_pct = (df[col].isna().sum() / len(df) * 100) if len(df) > 0 else 0
            if missing_pct > 50:
                issues.append({
                    "type": "high_missing_values",
                    "column": col,
                    "severity": "high",
                    "message": f"Column '{col}' has {missing_pct:.1f}% missing values",
                    "percentage": missing_pct,
                })
            elif missing_pct > 20:
                issues.append({
                    "type": "medium_missing_values",
                    "column": col,
                    "severity": "medium",
                    "message": f"Column '{col}' has {missing_pct:.1f}% missing values",
                    "percentage": missing_pct,
                })

        # Check for duplicates
        duplicates_pct = (df.duplicated().sum() / len(df) * 100) if len(df) > 0 else 0
        if duplicates_pct > 10:
            issues.append({
                "type": "high_duplicates",
                "severity": "high",
                "message": f"Dataset has {duplicates_pct:.1f}% duplicate rows",
                "percentage": duplicates_pct,
            })

        # Check for empty dataframe
        if len(df) == 0:
            issues.append({
                "type": "empty_file",
                "severity": "critical",
                "message": "File contains no data rows",
            })

        # Check for empty columns
        for col in df.columns:
            if df[col].isna().sum() == len(df):
                issues.append({
                    "type": "empty_column",
                    "column": col,
                    "severity": "medium",
                    "message": f"Column '{col}' is completely empty",
                })

        return to_json_safe(issues)

    @staticmethod
    def infer_column_mapping(df: pd.DataFrame) -> Dict[str, str]:
        column_mapping = {}

        # Common financial column patterns
        financial_patterns = {
            "revenue": ["revenue", "sales", "total_sales", "net_sales", "income"],
            "expenses": ["expenses", "costs", "cogs", "cost_of_goods"],
            "profit": ["profit", "net_profit", "earnings", "net_income"],
            "date": ["date", "transaction_date", "posting_date", "value_date"],
            "amount": ["amount", "total", "value", "quantity"],
            "account": ["account", "account_number", "account_id"],
        }

        for col in df.columns:
            col_lower = col.lower().replace("_", "").replace(" ", "")

            for pattern_key, patterns in financial_patterns.items():
                for pattern in patterns:
                    if pattern in col_lower:
                        column_mapping[col] = pattern_key
                        break
                if col in column_mapping:
                    break

        return column_mapping

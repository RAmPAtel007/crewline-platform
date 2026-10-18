from dataclasses import dataclass
from typing import List


@dataclass
class BenchmarkTask:
    id: str
    name: str
    category: str
    relative_path: str
    prompt: str
    max_attempts: int = 3


BENCHMARK_SUITE: List[BenchmarkTask] = [
    BenchmarkTask(
        id="task_01_math_calculator",
        name="Math Calculator",
        category="Arithmetic & Error Handling",
        relative_path="benchmarks/tasks/task_01_math_calculator",
        prompt="Fix the divide function in calc.py to properly divide a by b and raise ValueError('Cannot divide by zero') when b is 0",
        max_attempts=3,
    ),
    BenchmarkTask(
        id="task_02_jwt_auth",
        name="JWT Auth Validator",
        category="Authentication & Token Validation",
        relative_path="benchmarks/tasks/task_02_jwt_auth",
        prompt="Update decode_token in auth_token.py to check the 'exp' expiration timestamp and raise TokenExpiredError('Token has expired') if expired",
        max_attempts=3,
    ),
    BenchmarkTask(
        id="task_03_json_serializer",
        name="JSON Safe Serializer",
        category="Data Serialization",
        relative_path="benchmarks/tasks/task_03_json_serializer",
        prompt="Fix to_json_safe in serializer.py to serialize datetime objects to ISO 8601 strings and sets/frozensets to sorted lists",
        max_attempts=3,
    ),
    BenchmarkTask(
        id="task_04_string_parser",
        name="Markdown Link Parser",
        category="Regex & Text Processing",
        relative_path="benchmarks/tasks/task_04_string_parser",
        prompt="Fix extract_markdown_links in parser.py to match markdown links with empty text like [](url) and preserve query parameters",
        max_attempts=3,
    ),
    BenchmarkTask(
        id="task_05_security_config",
        name="Security Config Loader",
        category="Security & Env Credentials",
        relative_path="benchmarks/tasks/task_05_security_config",
        prompt="Update load_api_key in config_loader.py to remove the default fallback key and raise ValueError('API_KEY is required') if APP_API_KEY is not set",
        max_attempts=3,
    ),
]

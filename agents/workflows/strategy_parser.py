import json

from pydantic import ValidationError

from agents.tools.strategy_validator import StrategyDefinition


def parse_strategy(content: str) -> StrategyDefinition:
    try:
        value = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError("The model did not return valid JSON.") from error

    if not isinstance(value, dict):
        raise ValueError("The model response must be a JSON object.")

    try:
        return StrategyDefinition.model_validate(value)
    except ValidationError as error:
        raise ValueError(f"The model returned an invalid strategy: {error}") from error

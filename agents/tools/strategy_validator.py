from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrategyDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    fast_window: int = Field(ge=2, le=50)
    slow_window: int = Field(ge=3, le=120)
    initial_capital: float = Field(ge=100, le=10_000_000, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_window_order(self):
        if self.fast_window >= self.slow_window:
            raise ValueError("fast_window must be less than slow_window")
        return self

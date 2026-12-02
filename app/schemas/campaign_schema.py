from pydantic import BaseModel, Field, model_validator


class CampaignCreate(BaseModel):
    name: str = Field(min_length=3)
    subject: str = Field(min_length=3)
    body: str = Field(min_length=5)
    recipient_group: str = "all_customers"


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3)
    subject: str | None = Field(default=None, min_length=3)
    body: str | None = Field(default=None, min_length=5)
    recipient_group: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def reject_null_values(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

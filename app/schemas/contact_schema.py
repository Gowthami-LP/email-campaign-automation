from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


def _validate_consent(
    is_subscribed: bool | None,
    consent_at: datetime | None,
    consent_source: str | None,
    fields_set: set[str],
) -> None:
    consent_fields = {"consent_at", "consent_source"}
    if is_subscribed is True:
        if consent_at is None or not consent_source:
            raise ValueError(
                "Opting in requires consent_at and consent_source"
            )
    elif consent_fields.intersection(fields_set):
        raise ValueError(
            "Consent metadata can only be provided when opting in"
        )


class ContactUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    email: EmailStr | None = None
    is_subscribed: bool | None = None
    consent_at: datetime | None = None
    consent_source: str | None = Field(default=None, min_length=1)

    @field_validator("name", "consent_source", mode="before")
    @classmethod
    def normalize_text(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def validate_update(self):
        for field in ("name", "email", "is_subscribed"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        _validate_consent(
            self.is_subscribed,
            self.consent_at,
            self.consent_source,
            self.model_fields_set,
        )
        return self


class ContactReplace(BaseModel):
    name: str = Field(min_length=1)
    email: EmailStr
    is_subscribed: bool
    consent_at: datetime | None = None
    consent_source: str | None = Field(default=None, min_length=1)

    @field_validator("name", "consent_source", mode="before")
    @classmethod
    def normalize_text(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def validate_consent(self):
        _validate_consent(
            self.is_subscribed,
            self.consent_at,
            self.consent_source,
            self.model_fields_set,
        )
        return self

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SMSDelivery:
    message_id: str


class SMSProvider(ABC):
    """Delivery contract; this interface does not verify or authorize a login.

    Future adapters must not log codes or credentials. Delivery acceptance is
    not evidence that the phone number has been verified.
    """

    @abstractmethod
    def send_verification_code(self, phone_number: str, code: str) -> SMSDelivery:
        raise NotImplementedError

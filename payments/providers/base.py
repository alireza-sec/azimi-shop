from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class PaymentRequest:
    order_reference: str
    amount: Decimal
    currency: str
    callback_url: str
    idempotency_key: str


@dataclass(frozen=True)
class PaymentSession:
    reference: str
    redirect_url: str


@dataclass(frozen=True)
class PaymentVerification:
    reference: str
    status: Literal['pending', 'paid', 'failed']
    amount: Decimal
    currency: str
    transaction_id: str = ''


class PaymentProvider(ABC):
    """Gateway contract; amounts always carry an explicit currency/unit.

    An adapter must verify with the gateway server, not trust redirect parameters.
    Currency conversion (including toman/rial) must be explicit in the adapter.
    """

    @abstractmethod
    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        raise NotImplementedError

    @abstractmethod
    def verify_payment(self, reference: str) -> PaymentVerification:
        raise NotImplementedError

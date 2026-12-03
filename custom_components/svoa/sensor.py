"""Sensorer: ett datum per kärl plus en sammanfattande "nästa hämtning"."""

from __future__ import annotations

from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import SvoaConfigEntry
from .const import ATTRIBUTION, BASE_URL, DOMAIN, MANUFACTURER
from .coordinator import SvoaCoordinator
from .parser import Pickup

PARALLEL_UPDATES = 0

_ICON_BY_KEYWORD = (
    ("matavfall", "mdi:food-apple-outline"),
    ("restavfall", "mdi:trash-can-outline"),
    ("papper", "mdi:package-variant-closed"),
    ("plast", "mdi:recycle-variant"),
    ("glas", "mdi:glass-fragile"),
    ("metall", "mdi:hammer-screwdriver"),
    ("trädgård", "mdi:leaf"),
)


def icon_for_group(group: str) -> str:
    """Välj ikon utifrån vad kärlet heter."""
    lowered = group.lower()
    for keyword, icon in _ICON_BY_KEYWORD:
        if keyword in lowered:
            return icon
    return "mdi:delete-outline"


class SvoaBaseSensor(CoordinatorEntity[SvoaCoordinator], SensorEntity):
    """Gemensam bas: device = adressen, attribution, datum som device class.

    Entiteterna sätter sitt eget ``entity_id`` (HA:s dokumenterade sätt att
    föreslå entity-id) i stället för att låta det byggas av enhetsnamnet. Det
    ger korta, förutsägbara id:n (``sensor.svoa_next_pickup``) som inte läcker
    gatuadressen till dashboards, URL:er eller exporter – adressen syns bara på
    enheten. Krockar två adresser får den andra ett ``_2``-suffix av HA.
    """

    _attr_attribution = ATTRIBUTION
    _attr_device_class = SensorDeviceClass.DATE
    _attr_entity_registry_enabled_default = True

    def __init__(self, coordinator: SvoaCoordinator, entry: SvoaConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._address = coordinator.address
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=self._address,
            manufacturer=MANUFACTURER,
            model="Sophämtning",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=BASE_URL,
        )

    @property
    def _today(self) -> date:
        return dt_util.now().date()


class SvoaBinSensor(SvoaBaseSensor):
    """Ett kärl: state = nästa hämtningsdatum (ISO-datum i state-maskinen)."""

    def __init__(
        self, coordinator: SvoaCoordinator, entry: SvoaConfigEntry, group_slug: str
    ) -> None:
        super().__init__(coordinator, entry)
        pickup = coordinator.data.bins[group_slug]
        self._group_slug = group_slug
        self._attr_name = f"SVOA {pickup.group}"
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{group_slug}"
        self._attr_icon = icon_for_group(pickup.group)
        self.entity_id = f"sensor.{DOMAIN}_{group_slug}"

    @property
    def _pickup(self) -> Pickup | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.bins.get(self._group_slug)

    @property
    def available(self) -> bool:
        """Otillgänglig vid misslyckad poll – men entiteten avregistreras aldrig."""
        return super().available and self._pickup is not None

    @property
    def native_value(self) -> date | None:
        pickup = self._pickup
        return None if pickup is None else pickup.execution_date

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        pickup = self._pickup
        if pickup is None:
            return {}
        return {
            "group": pickup.group,
            "weekday": pickup.weekday,
            "fetch_frequency": pickup.fetch_frequency,
            "days_until": pickup.days_until(self._today),
        }


class SvoaNextPickupSensor(SvoaBaseSensor):
    """Närmaste hämtning oavsett kärl."""

    _attr_name = "SVOA Nästa hämtning"
    _attr_icon = "mdi:calendar-arrow-right"

    def __init__(self, coordinator: SvoaCoordinator, entry: SvoaConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_next_pickup"
        self.entity_id = f"sensor.{DOMAIN}_next_pickup"

    @property
    def native_value(self) -> date | None:
        if self.coordinator.data is None:
            return None
        pickup = self.coordinator.data.next_pickup
        return None if pickup is None else pickup.execution_date

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        data = self.coordinator.data
        if data is None or (pickup := data.next_pickup) is None:
            return {}
        same_day = sorted(
            p.group for p in data.bins.values() if p.execution_date == pickup.execution_date
        )
        return {
            "days_until": pickup.days_until(self._today),
            "weekday": pickup.weekday,
            "groups": same_day,
            "group": ", ".join(same_day),
        }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SvoaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Skapa en sensor per kärl plus sammanfattningen."""
    coordinator: SvoaCoordinator = hass.data[DOMAIN][entry.entry_id]

    known = set(coordinator.data.bins)
    async_add_entities(
        [SvoaBinSensor(coordinator, entry, group_slug) for group_slug in known]
        + [SvoaNextPickupSensor(coordinator, entry)]
    )

    # Nya kärl (t.ex. utökat abonnemang) ska dyka upp utan att integrationen
    # laddas om manuellt.
    @callback
    def _async_add_new_groups() -> None:
        if coordinator.data is None:
            return
        new_groups = set(coordinator.data.bins) - known
        if not new_groups:
            return
        known.update(new_groups)
        async_add_entities(
            [SvoaBinSensor(coordinator, entry, group_slug) for group_slug in new_groups]
        )

    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_groups))

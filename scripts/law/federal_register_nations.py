"""The nations a 1936-1993 Federal Register document names, as today's nation profiles.

The Register prints the names nations used then ("Papago Tribe of Arizona", "Devils Lake Sioux Tribe", "Pueblo of San
Juan"), their reservations, and shortened names. `nations_named` gives the profile, or profiles, each name means:

  1. a profile's own recorded name (scripts/law/nation_names.py), whether or not the nation is federally recognized;
  2. EARLIER_NAMES below, written by hand from the names left over;
  3. the matching the Serial Set uses (scripts/law/serial_set_tags.py), and then the same with "Reservation", "Pueblo",
     "Native Village" and similar words set aside, where one nation alone fits.

A name many nations share ("Sioux", "Apache"), a village or regional corporation, a housing authority and the names in
NO_LINK link none, so no document is tied to a nation that another was meant.
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nation_names  # noqa: E402
import serial_set_tags as serial_set  # noqa: E402

YAKAMA = "confederated-tribes-and-bands-of-the-yakama-nation"
TOHONO = "tohono-oodham-nation-of-arizona"
WIND_RIVER = ["eastern-shoshone-tribe-of-the-wind-river-reservation", "northern-arapaho-tribe-of-the-wind-river-reservation"]
# Agencies, consortiums and petitioning groups whose names hold a nation's, and names more than one nation shares.
NO_LINK = re.compile(
    r"^(?:Western|Southern) (?:Paiute|Shoshone)( Nation.*)?$|^San Juan$|^Cherokees?( Indians)?$|^Pott?awatt?omi\w*$|Great Lakes Indian Fish|Whaling "
    r"Commission|Business Committee|Tribal Office|IHA$|HA$|Housing Authority|Inter-?Tribal|Intertribal|Area Indian Nations|Wolf "
    r"Band|Development Corporation|Transition Team|of Canada|Munsee-Thames|Principal Creek|Lower Musk?ogee|Lower "
    r"Muscogee|Kikiallus|Lower Skagit|Kaweah|Lumbee|Brotherton|Eastern Creek|Cherokee Band of Shawnee|Grand River|Miami (Nation|Indians)"
    r" (of Indiana|of Indians of the State|of Oklahoma and)|Kansas Delaware|Idaho Delaware|Tuscarora Nation of North Carolina|Irrigation"
    r" Project|Agency$|Jackson County, Alabama|Southeastern Cherokee|Consolidated Bahweting|Tribal Farms|Utility Authority", re.I)
# Names the Register printed for nations whose profiles use another name today.
EARLIER_NAMES = [(re.compile(pattern, re.I), nations) for pattern, nations in [
    (r"^Five Civilized Tribes", ["cherokee-nation", "the-chickasaw-nation", "the-choctaw-nation-of-oklahoma", "the-muscogee-nation", "the-seminole-nation-of-oklahoma"]),
    (r"\bZuni\b", ["zuni-tribe-of-the-zuni-reservation"]),
    (r"Shoshone-Bannock", ["shoshone-bannock-tribes-of-the-fort-hall-reservation"]),
    (r"^Yurok( Indian)?( Tribe| Reservation)?$|^Yurok Tribe", ["yurok-tribe-of-the-yurok-reservation"]),
    (r"\bYakima\b|\bYakama\b", [YAKAMA]),
    (r"^(The )?Ute( Indian)? Tribe( of (the )?(Uintah|Utah).*)?$|^Uintah (and|&) Ouray", ["ute-indian-tribe-of-the-uintah-and-ouray-reservation"]),
    (r"^Ute Mountain", ["ute-mountain-ute-tribe"]),
    (r"^Southern Ute", ["southern-ute-indian-tribe-of-the-southern-ute-reservation"]),
    (r"^Consolidated Ute", ["southern-ute-indian-tribe-of-the-southern-ute-reservation", "ute-mountain-ute-tribe"]),
    (r"San Pasqual", ["san-pasqual-band-of-diegueno-mission-indians-of-california"]),
    (r"\bNava(j|h)o(es|s)?\b(?!.*(Hopi|Utility))", ["navajo-nation"]),
    (r"San Juan Pueblo|Pueblo of San Juan", ["ohkay-owingeh"]),
    (r"^Mille Lacs", ["mille-lacs-band"]),
    (r"^White Earth", ["white-earth-band"]),
    (r"^Leech Lake", ["leech-lake-band"]),
    (r"^Grand Portage", ["grand-portage-band"]),
    (r"^Fond du Lac", ["fond-du-lac-band"]),
    (r"^Sisseton(-| and |/)Wahpeton", ["sisseton-wahpeton-oyate-of-the-lake-traverse-reservation"]),
    (r"^Devil'?s Lake Sioux", ["spirit-lake-tribe"]),
    (r"^Oneida( Tribe of Indians| Tribe| Nation| Indians)? of Wisconsin", ["oneida-nation"]),
    (r"^Shoshone( Indian)? Tribe of (Indians of )?the Wind River", WIND_RIVER[:1]),
    (r"^(Northern )?Arapahoe?( Indian)? Tribe of (Indians of )?the Wind River", WIND_RIVER[1:]),
    (r"Wind River|Shoshone(-| and |, )Arapahoe?", WIND_RIVER),
    (r"^Arapahoe?( Indian)? Tribe$", ["northern-arapaho-tribe-of-the-wind-river-reservation"]),
    (r"^Ponca Tribe of (Native Americans of )?Nebraska", ["ponca-tribe-of-nebraska"]),
    (r"\bPapago\b(?!.*(Utility|Pima))", [TOHONO]),
    (r"^San Xavier|^Schuk Toak|^Gila Bend", [TOHONO]),
    (r"^Agua Caliente|Palm Springs Band", ["agua-caliente-band-of-cahuilla-indians-of-the-agua-caliente-indian-reservation"]),
    (r"^(Absentee )?Delaware (Tribe )?of Western Oklahoma|^Absentee (Delaware Tribe of Western|Band of Delaware)", ["delaware-nation"]),
    (r"^Jamestown (S'?|C)?K?l+allam", ["jamestown-sklallam-tribe"]),
    (r"^Port Gamble", ["port-gamble-sklallam-tribe"]),
    (r"^Lower Elwha", ["lower-elwha-tribal-community"]),
    (r"^Rincon\b", ["rincon-band-of-luiseno-indians"]),
    (r"^La Jolla", ["la-jolla-band-of-luiseno-indians"]),
    (r"^Pauma", ["pauma-band-of-luiseno-mission-indians-of-the-pauma-and-yuima-reservation"]),
    (r"^Soboba", ["soboba-band-of-luiseno-indians"]),
    (r"^Pechanga", ["pechanga-band-of-indians"]),
    (r"^Campo\b", ["campo-band-of-diegueno-mission-indians-of-the-campo-indian-reservation"]),
    (r"^Manzanita", ["manzanita-band-of-diegueno-mission-indians-of-the-manzanita-reservation"]),
    (r"^Sycuan", ["sycuan-band-of-the-kumeyaay-nation"]),
    (r"^Augustine", ["augustine-band-of-cahuilla-indians"]),
    (r"^Twenty-? ?nine Palms", ["twenty-nine-palms-band-of-mission-indians-of-california"]),
    (r"^Torres[- ]Martinez", ["torres-martinez-desert-cahuilla-indians"]),
    (r"(Aleut Communit\w+|Pribilof|Tribal Government|Village Council) .*St\. ?(Paul|George)", ["pribilof-islands-aleut-communities-of-st-paul-and-st-george-islands"]),
    (r"McDowell", ["fort-mcdowell-yavapai-nation"]),
    (r"^Gila (River )?(Pima|Indian)", ["gila-river-indian-community-of-the-gila-river-indian-reservation"]),
    (r"^Salt River", ["salt-river-pima-maricopa-indian-community-of-the-salt-river-reservation"]),
    (r"^F(ort|t\.?) Moj?h?ave|^Fort Mojave", ["fort-mojave-indian-tribe"]),
    (r"^Pine Ridge", ["oglala-sioux-tribe"]),
    (r"^Confederated Tribes of the Goshute", ["confederated-tribes-of-the-goshute-reservation"]),
    (r"^Creek Nation of Oklahoma|^Muscogee|^Muskogee \(?Creek", ["the-muscogee-nation"]),
    (r"^Lac Courte Oreilles", ["lac-courte-oreilles-band-of-lake-superior-chippewa-indians-of-wisconsin"]),
    (r"^Lac du Flambeau", ["lac-du-flambeau-band-of-lake-superior-chippewa-indians-of-the-lac-du-flambeau-reservation-of-wisconsin"]),
    (r"^Bad River", ["bad-river-band-of-the-lake-superior-tribe-of-chippewa-indians-of-the-bad-river-reservation"]),
    (r"^Pueblos of Zia and Jemez", ["pueblo-of-jemez", "pueblo-of-zia"]),
    (r"^Chippewa[- ]Cree|Rocky Boy", ["chippewa-cree-indians-of-the-rocky-boys-reservation"]),
    (r"^Covelo|^Round Valley", ["round-valley-indian-tribes-round-valley-reservation"]),
    (r"^(Apache Tribe of the )?Mescalero|^Apache Tribe of Mescalero", ["mescalero-apache-tribe-of-the-mescalero-reservation"]),
    (r"^F(or)?t\.? Apache|^White Mountain (Apache|Indian Res)", ["white-mountain-apache-tribe-of-the-fort-apache-reservation"]),
    (r"^Coeur d'Alene", ["coeur-dalene-tribe"]),
    (r"^Burns ", ["burns-paiute-tribe"]),
    (r"^Standing Rock", ["standing-rock-sioux-tribe-of-north-and-south-dakota"]),
    (r"^Qualla|^Eastern Cherokee|^E\. Cherokee", ["eastern-band-of-cherokee-indians"]),
    (r"^Hoopa( Tribe| Valley.*)?$", ["hoopa-valley-tribe"]),
    (r"^(Shivwits|Kanosh|Koosharem|Indian Peaks|Cedar) Band", ["paiute-indian-tribe-of-utah"]),
    (r"^Prairie Island", ["prairie-island-indian-community-in-the-state-of-minnesota"]),
    (r"^Prairie Band", ["prairie-band-potawatomi-nation"]),
    (r"^Smith River Ranch", ["tolowa-dee-ni-nation"]),
    (r"Timbi-?sha", ["timbisha-shoshone-tribe"]),
    (r"^Fort Peck", ["assiniboine-and-sioux-tribes-of-the-fort-peck-indian-reservation"]),
    (r"^Kar[ou]k( Tribe.*)?$", ["karuk-tribe"]),
    (r"^Fallon\b", ["paiute-shoshone-tribe-of-the-fallon-reservation-and-colony"]),
    (r"^Texas (Band of )?(the )?Kickapoo", ["kickapoo-traditional-tribe-of-texas"]),
    (r"^Kickapoo Tribe of (Kansas|Indians in Kansas)", ["kickapoo-tribe-of-indians-of-the-kickapoo-reservation-in-kansas"]),
    (r"^(Hualapai|Walapai)", ["hualapai-indian-tribe-of-the-hualapai-indian-reservation"]),
    (r"^Pyramid", ["pyramid-lake-paiute-tribe-of-the-pyramid-lake-reservation"]),
    (r"^Jicarilla", ["jicarilla-apache-nation"]),
    (r"^San Carlos", ["san-carlos-apache-tribe-of-the-san-carlos-reservation"]),
    (r"^(Hominy|Greyhorse|Pawhuska) Indian Village", ["the-osage-nation"]),
    (r"^Choctaws?( \(|, )(Mississippi|MS)", ["mississippi-band-of-choctaw-indians"]),
    (r"^Seminoles?, FL", ["seminole-tribe-of-florida"]),
    (r"^Winnebago (Tribe|Indians) of Wisconsin|^Wisconsin Winnebago", ["ho-chunk-nation-of-wisconsin"]),
    (r"^Cherokee Delawares", ["delaware-tribe-of-indians"]),
    (r"^Caddo and Delaware", ["caddo-nation-of-oklahoma", "delaware-nation"]),
    (r"^Kiowa, Comanche,? and Apache", ["apache-tribe-of-oklahoma", "comanche-nation", "kiowa-tribe"]),
    (r"^Lower Brule", ["lower-brule-sioux-tribe-of-the-lower-brule-reservation"]),
    (r"^Crow Creek", ["crow-creek-sioux-tribe-of-the-crow-creek-reservation"]),
    (r"^Cheyenne River", ["cheyenne-river-sioux-tribe-of-the-cheyenne-river-reservation"]),
    (r"^Rosebud", ["rosebud-sioux-tribe-of-the-rosebud-indian-reservation"]),
    (r"^Blackfeet", ["blackfeet-tribe-of-the-blackfeet-indian-reservation-of-montana"]),
    (r"^Puyallup", ["puyallup-tribe-of-the-puyallup-reservation"]),
    (r"^(St\.|Saint) Regis", ["saint-regis-mohawk-tribe"]),
    (r"^Red Lake (Reservation|Band)|^Red Lake$", ["red-lake-band-of-chippewa-indians"]),
    (r"^Isabella", ["saginaw-chippewa-indian-tribe-of-michigan"]),
    (r"^Tlingit and Haida", ["central-council-of-the-tlingit-and-haida-indian-tribes"]),
    (r"^Tongue River", ["northern-cheyenne-tribe-of-the-northern-cheyenne-indian-reservation"]),
    (r"^Isleta", ["pueblo-of-isleta"]),
    (r"^Acoma", ["pueblo-of-acoma"]),
    (r"^Santo Domingo", ["santo-domingo-pueblo"]),
    (r"^(Elko|Battle Mountain|South Fork) (Indian )?(Colony|Reservation)|^Te-?Moak", ["te-moak-tribe-of-western-shoshone-indians-of-nevada"]),
    (r"^(Carson|Dresslerville) (Indian )?Colony", ["washoe-tribe-of-nevada-and-california"]),
    (r"^Ely (Indian )?Colony", ["ely-shoshone-tribe-of-nevada"]),
    (r"^Duckwater", ["duckwater-shoshone-tribe"]),
    (r"^Pinoleville", ["pinoleville-pomo-nation"]),
    (r"^Jackson Ranch", ["jackson-band-of-miwuk-indians"]),
    (r"^Hopland", ["hopland-band-of-pomo-indians"]),
    (r"^Walker River", ["walker-river-paiute-tribe-of-the-walker-river-reservation"]),
    (r"^Yankton\b", ["yankton-sioux-tribe-of-south-dakota"]),
    (r"^Flandreau", ["flandreau-santee-sioux-tribe-of-south-dakota"]),
    (r"^Upper Lake Ranch", ["habematolel-pomo-of-upper-lake"]),
]]

SET_ASIDE = {"reservation", "rancheria", "colony", "pueblo", "community", "mission", "native", "village", "council", "inc", "incorporated", "tribal", "in", "at",
             "on", "a", "government", "sept", "limited"}
CORPORATION = re.compile(r"\b(Corp(oration)?s?|Inc(orporated)?|Limited|Ltd|Company|Natives|Association|Authority|Council|Confederacy|Enterprises?|School|College)\b", re.I)
NATION_WORD = re.compile(r"Tribe|Band|Nation\b|Community|Pueblo|Village")


def shortened(name: str) -> str:
    """The name without its place words: "Pueblo of Taos" and "Taos Pueblo" are both "tao"."""
    return " ".join(word for word in serial_set.normal(re.sub(r"\([^)]*\)", " ", name)).split() if word not in SET_ASIDE)


class Nations:
    def __init__(self) -> None:
        self.recorded = nation_names.NationNames().recorded
        self.names, self.by_treaty, self.officials = serial_set.profile_names()
        self.short: dict[str, set[str]] = collections.defaultdict(set)
        for path in sorted(serial_set.TRIBES.glob("*/*.yaml")):
            profile = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if not any(entry.get("type") == "federal" for entry in profile.get("recognition") or []):
                continue
            names = profile.get("names") or {}
            listed = [names.get("official")]
            for group in ("alternate", "former", "self_designation"):
                listed += [entry.get("name") if isinstance(entry, dict) else entry for entry in names.get(group) or []]
            for name in listed:
                key = shortened(name or "")
                for form in {key, serial_set.without_state(key)} - {""}:
                    self.short[form].add(profile["id"])
        self.seen: dict[str, list[str]] = {}

    def nations_named(self, name: str) -> list[str]:
        if name not in self.seen:
            self.seen[name] = self._nations(re.sub(r"\s+", " ", name).strip())
        return self.seen[name]

    def _nations(self, name: str) -> list[str]:
        exact = self.recorded.get(nation_names.normal(name), set())
        if len(exact) == 1 and serial_set.normal(name) not in serial_set.GENERIC:
            return sorted(exact)
        if NO_LINK.search(name) or (CORPORATION.search(name) and not NATION_WORD.search(name)):
            return []
        for pattern, nations in EARLIER_NAMES:
            if pattern.search(name):
                return nations
        fits = serial_set.nations_for(name, self.names, self.by_treaty, self.officials)
        if fits:
            return fits
        key = shortened(name)
        for form in (key, serial_set.without_state(key)):
            if form and form not in serial_set.GENERIC and len(self.short.get(form, ())) == 1:
                return sorted(self.short[form])
        return []

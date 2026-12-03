"""Generate the project's local, procedural corpus without external inputs."""

from dataclasses import dataclass
from random import Random


SOURCE = "MiniLM Lab"
SOURCE_VERSION = "synthetic-stories-v1"
USAGE = "local-training-and-evaluation-only"
MAX_DOCUMENT_BYTES = 1024

_NAMES = ("Aki", "Bea", "Cam", "Deni", "Eli", "Finn", "Hana", "Ida",
          "Jules", "Kai", "Lina", "Mika", "Noa", "Ola", "Rae", "Tomo")
_PLACES = (
    ("market", "under the striped awning"), ("garden", "beside the stone fountain"),
    ("harbor", "near the wooden bench"), ("library", "by the tall window"),
    ("schoolyard", "on the low wall"), ("orchard", "under an apple tree"),
    ("station", "next to the ticket booth"), ("workshop", "beside the tool cabinet"),
    ("town hall", "near the front steps"), ("park", "at the end of a gravel path"),
    ("greenhouse", "between two beds of herbs"), ("museum", "in the quiet courtyard"),
)
_OBJECTS = (
    ("lantern", "carry it by the handle"), ("compass", "watch the needle"),
    ("basket", "hold it with both hands"), ("notebook", "turn to a blank page"),
    ("watering can", "fill it halfway"), ("paper boat", "fold its corners"),
    ("paintbrush", "rinse it in a jar"), ("parcel", "check the label"),
    ("wind chime", "untangle the strings"), ("clock", "wind it slowly"),
    ("bell", "listen for its ring"), ("toy wagon", "tighten a loose wheel"),
)
_WEATHER = (
    "A light rain had just stopped.", "There was frost on the roof.",
    "A gust rattled the shutters.", "Sunlight slanted across the floor.",
    "Mist hung above the road.", "Thunder sounded far away.",
    "The morning air smelled of wet leaves.", "Thin clouds covered the moon.",
)
_REASONS = (
    "make a gift for a neighbor", "prepare for the weekend fair", "finish a class project",
    "return a borrowed object", "help a friend before lunch", "practice a new skill",
    "leave a surprise for the next visitor", "remember an afternoon walk",
)
_ENDINGS = (
    "They took the long way home.", "The two decided to try again tomorrow.",
    "A sparrow landed nearby just as they finished.", "They wrote the time in the diary.",
    "Someone called them in for soup.", "They put everything back before leaving.",
    "On the walk back they talked about what went wrong.", "They waited until the light faded.",
)
_TEMPLATES = (
    "{weather} {person} met {friend} at the {place} to {reason}. "
    "They found a {item} {spot}. {friend} showed {person} how to {action}. {ending}",
    "At the {place}, {person} heard {friend} call from {spot}. "
    '"Do you know how to {action}?" asked {friend}, pointing to a {item}. '
    "They had promised to {reason}. {weather} {ending}",
    "{person} left a {item} {spot} at the {place}. "
    "{weather} When {friend} arrived, the two talked about how to {action}. "
    "They wanted to {reason}. {ending}",
    "Before leaving for the {place}, {friend} asked {person} to {reason}. "
    "{weather} They stopped {spot} and looked for a {item}. "
    '{person} said, "I can show you how to {action}." {ending}',
)


@dataclass(frozen=True, slots=True)
class Document:
    document_id: str
    origin_id: str
    text: str


def generate_documents(seed: int, count: int, variant_every: int) -> list[Document]:
    if count < 1 or variant_every < 1:
        raise ValueError("count and variant_every must be positive")

    rng = Random(seed)
    documents = []
    for index in range(1, count + 1):
        document_id = f"story-{index:05d}"
        person, friend = rng.sample(_NAMES, 2)
        place, spot = rng.choice(_PLACES)
        item, action = rng.choice(_OBJECTS)
        text = rng.choice(_TEMPLATES).format(
            weather=rng.choice(_WEATHER), person=person, friend=friend, place=place, spot=spot,
            item=item, action=action, reason=rng.choice(_REASONS), ending=rng.choice(_ENDINGS),
        )
        documents.append(Document(document_id, document_id, text))
        if index % variant_every == 0:
            mutation = text.swapcase() if index // variant_every % 2 else text + " They kept their note."
            documents.append(Document(f"{document_id}-variant", document_id, mutation))
    return documents

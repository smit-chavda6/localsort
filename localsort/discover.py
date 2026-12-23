"""New folders for photos that don't fit any existing folder.

LocalSort knows many more everyday subjects than it has folders for. When a
photo matches one of these clearly better than every existing folder, LocalSort
creates that folder (inside an existing main folder where it belongs, like
Nature/Snow, or as a new main folder, like Musical instruments), files the
photo there, and remembers the folder for this library so later photos of the
same kind go straight into it.

The bar for "clearly better" was measured on real photos: see MARGIN below.
"""

from __future__ import annotations

# (main folder, subfolder or None for a new main folder, descriptions)
NEW_FOLDER_IDEAS: list[tuple[str, str | None, list[str]]] = [
    # inside existing main folders
    ("Nature", "Snow", ["snow", "a snowy landscape", "a snowy street"]),
    ("Nature", "Deserts", ["a desert", "sand dunes"]),
    ("Nature", "Rain and storms", ["rain", "a thunderstorm", "lightning in the sky"]),
    ("Nature", "Space", ["the moon", "stars and galaxies", "a telescope photo of the night sky"]),
    ("Sports", "Swimming", ["a swimming pool", "people swimming"]),
    ("Sports", "Snow sports", ["skiing", "a ski slope", "snowboarding"]),
    ("Sports", "Cycling", ["cycling", "a cycle race"]),
    ("Sports", "Water sports", ["surfing", "kayaking", "sailing"]),
    ("Events", "Graduations", ["a graduation ceremony", "students in graduation gowns"]),
    ("Events", "Christmas", ["a christmas tree", "christmas decorations"]),
    ("Events", "Halloween", ["halloween costumes", "carved pumpkins"]),
    ("Events", "Fireworks", ["fireworks in the night sky"]),
    ("Travel", "Camping", ["a tent at a campsite", "camping in the outdoors"]),
    ("Travel", "Hiking", ["hiking on a trail", "a hiker with a backpack"]),
    ("Travel", "Amusement parks", ["an amusement park", "a roller coaster", "a ferris wheel"]),
    ("Travel", "Museums", ["a museum", "an art gallery", "a museum exhibit"]),
    ("Travel", "Bridges", ["a bridge"]),
    ("Travel", "Night city", ["a city at night", "city lights at night"]),
    ("Travel", "Places of worship", ["the inside of a church", "a mosque", "a cathedral"]),
    ("Home", "Bathrooms", ["a bathroom"]),
    ("Home", "Garden", ["a back garden", "a garden with a lawn"]),
    ("Home", "House outside", ["the outside of a house", "a front door", "a building facade"]),
    ("Home", "Laundry", ["a laundromat", "washing machines", "laundry"]),
    ("Food", "Fruit and vegetables", ["fruit", "vegetables", "a bowl of fruit"]),
    ("Food", "Baking", ["bread", "a bakery", "baking at home"]),
    ("Food", "Markets", ["a food market", "a market stall"]),
    ("Documents", "Maps", ["a map"]),
    ("Documents", "Charts", ["a chart", "a graph", "a diagram"]),
    ("Documents", "Money", ["banknotes", "coins", "a credit card"]),
    ("Documents", "Books", ["the pages of an open book", "a book cover"]),
    ("Screenshots", "Memes", ["a meme", "a funny picture with a caption"]),
    ("Screenshots", "Games", ["a screenshot of a video game"]),
    ("Animals", "Insects", ["an insect", "a butterfly", "a bee"]),
    ("Animals", "Farm animals", ["a sheep", "a goat", "chickens", "a farm animal"]),
    ("Animals", "Sea life", ["fish underwater", "an aquarium with fish", "a coral reef"]),
    ("Animals", "Reptiles", ["a lizard", "a snake", "a turtle"]),
    ("Vehicles", "Trucks", ["a truck", "a lorry", "a tractor"]),
    ("Vehicles", "Aircraft", ["a helicopter", "a small plane"]),
    ("Art", "Street art", ["graffiti", "a mural", "street art"]),
    ("Art", "Sculptures", ["a sculpture", "a statue"]),
    ("People", "Babies", ["a newborn baby", "a baby sleeping"]),
    # new main folders
    ("Musical instruments", None, ["a guitar", "a piano", "a drum kit", "a violin",
                                   "a music studio with instruments"]),
    ("Books and reading", None, ["a bookshelf full of books", "a library", "a bookshop"]),
    ("Clothes and fashion", None, ["clothes on hangers", "a clothes shop", "an outfit",
                                   "a dress"]),
    ("Shoes", None, ["a pair of shoes", "sneakers", "a shoe shop"]),
    ("Jewellery and watches", None, ["jewellery", "a necklace", "a ring", "a wristwatch",
                                     "a jewellery shop"]),
    ("Toys and games", None, ["toys", "a toy shop", "a board game", "lego bricks"]),
    ("Electronics", None, ["a laptop computer", "a smartphone", "headphones",
                           "computer equipment"]),
    ("Tools and DIY", None, ["tools", "a workshop", "a drill", "home repairs"]),
    ("Shopping", None, ["a supermarket aisle", "a shopping mall", "a shop interior",
                        "shopping bags",
        "people shopping in a supermarket"]),
    ("Schools", None, ["a classroom", "a school", "students in a classroom",
        "children at school"]),
    ("Work", None, ["an office", "a desk with a computer at work", "a meeting room",
        "people in a conference room"]),
    ("Health", None, ["a hospital room", "a doctor", "medicine and pills", "a pharmacy"]),
    ("Construction", None, ["a construction site", "a building under construction",
                            "a crane"]),
    ("Playgrounds", None, ["a children's playground", "a swing and a slide"]),
    ("Fuel and charging", None, ["a petrol station", "a gas station", "an electric car charger"]),
    ("Beauty", None, ["makeup", "cosmetics", "a hair salon", "nail polish"]),
    ("Science", None, ["a laboratory", "a microscope", "a science experiment"]),
]

# When a photo gets a new folder. Chosen (with an earlier version of the folder
# scores) on 216 real photos that fit the
# folder list and 75 that don't (music studios, bookshops, classrooms, hospital
# rooms, ski slopes...), including gyms and bakeries as traps that should stay
# in Sports/Fitness and Food:
# - its best new-folder idea must beat its best existing folder by MARGIN;
# - a new folder in a DIFFERENT main folder only when the sorter is less than
#   CROSS_MAIN_BELOW sure, and never out of Documents or Screenshots (those are
#   about what kind of picture it is, not what it shows).
# Rechecked with the current scores: 0.005 to 0.015 differ by less than half a point.
MARGIN = 0.015
CROSS_MAIN_BELOW = 0.6
PROTECTED_MAINS = {"Documents", "Screenshots"}


def idea_folders() -> dict[str, list[str]]:
    """{'Nature/Snow': [...], 'Musical instruments': [...]}"""
    out = {}
    for main, sub, descriptions in NEW_FOLDER_IDEAS:
        out[f"{main}/{sub}" if sub else main] = descriptions
    return out


class Discoverer:
    """Suggests a new folder for a photo that fits no existing folder well."""

    def __init__(self, classifier):
        from .model import Classifier

        self.classifier = classifier
        ideas = {k: v for k, v in idea_folders().items() if k not in classifier.categories}
        self.ideas = Classifier(ideas, model=classifier.model) if ideas else None

    def descriptions(self, folder: str) -> list[str]:
        return idea_folders()[folder]

    def suggest(self, pred) -> str | None:
        """The new folder this photo should go in, or None."""
        from .model import main_of

        if self.ideas is None or pred.embedding is None or pred.learned:
            return None
        if main_of(pred.category) in PROTECTED_MAINS:
            return None
        sims = self.ideas.folder_similarities(pred.embedding[None, :])[0]
        # (The best idea may have been created a moment ago for an earlier photo
        # in the same batch; the caller then simply files this one there too.)
        i = int(sims.argmax())
        folder = self.ideas.names[i]
        if float(sims[i]) - pred.best_similarity < MARGIN:
            return None
        if main_of(folder) != main_of(pred.category) and pred.confidence >= CROSS_MAIN_BELOW:
            return None
        return folder


def can_discover(classifier) -> bool:
    """Only the real image model can (stand-ins in tests and older code can't)."""
    return all(hasattr(classifier, a) for a in ("model", "categories", "add_folders",
                                                 "classify_embeddings"))

"""The folder list: main folders, each with subfolders.

Each subfolder is described by a few short phrases. The AI compares a photo with
every phrase; a subfolder scores as its best-matching phrase, and a main folder
as its best subfolder. Photos are filed as  Main/Sub/Year/photo.jpg.

Photos that fit none of these well can get a new folder of their own: see
NEW_FOLDER_IDEAS in discover.py.
"""

from __future__ import annotations

# main folder -> subfolder -> descriptions
TAXONOMY: dict[str, dict[str, list[str]]] = {
    "People": {
        "Selfies": ["a selfie", "a close-up selfie of a person's face taken with a phone"],
        "Portraits": ["a portrait photo of a person", "a photo of a man", "a photo of a woman",
                      "a head and shoulders photo of a person"],
        "Groups": ["a group photo of friends", "a photo of a group of people posing together",
                   "a family photo"],
        "Children": ["a photo of a child", "a photo of a baby", "kids playing"],
    },
    "Events": {
        "Birthdays": ["a birthday party", "a birthday cake with candles"],
        "Weddings": ["a wedding", "a bride and groom", "a wedding ceremony"],
        "Parties": ["people at a party", "a celebration", "a banquet hall with tables set for a party"],
        "Concerts": ["a concert", "a band playing music on stage", "a live performance on a stage"],
        "Festivals": ["a festival", "a religious festival", "festival lights and decorations"],
    },
    "Food": {
        "Meals": ["a plate of food", "a dish of food", "a home-cooked meal", "a bowl of food"],
        "Desserts": ["a dessert", "a cake", "ice cream", "sweets and pastries"],
        "Drinks": ["a cup of coffee", "a cup of tea", "a drink in a glass", "a cocktail"],
        "Restaurants": ["the inside of a restaurant", "a cafe", "people eating at a restaurant"],
    },
    "Documents": {
        "Receipts": ["a receipt", "a shopping receipt", "a printed bill with prices"],
        "ID cards": ["an identity card", "a passport", "a driving licence", "an ID card with a photo"],
        "Letters": ["a printed letter", "a page of printed text", "a document page"],
        "Forms": ["a filled-in form", "a scanned paper form", "an application form"],
        "Notes": ["handwritten notes", "a page of handwriting", "a whiteboard with writing"],
        "Tickets": ["a ticket", "a boarding pass", "a train ticket", "an event ticket"],
    },
    "Screenshots": {
        "Chats": ["a screenshot of a chat conversation", "a screenshot of text messages on a phone"],
        "Websites": ["a screenshot of a website", "a screenshot of a web page"],
        "Apps": ["a screenshot of a phone app", "a screenshot of a computer program",
                 "a screenshot of a phone home screen"],
    },
    "Nature": {
        "Mountains": ["mountains", "a mountain landscape", "snowy mountain peaks"],
        "Forests": ["a forest", "trees in a forest", "a path through the woods"],
        "Water": ["a lake", "a river", "a waterfall", "the sea from the shore"],
        "Flowers and plants": ["flowers", "a close-up of a flower", "plants and leaves", "a garden"],
        "Sky": ["a sunset", "a sunrise", "the sky and clouds", "a night sky with stars"],
        "Fields": ["a grassy field", "a meadow", "farmland", "grass"],
    },
    "Travel": {
        "Beaches": ["a beach", "a sandy beach by the sea", "the coast"],
        "Cities": ["a city street", "skyscrapers", "downtown buildings", "a busy city square"],
        "Landmarks": ["a famous landmark", "a temple", "a castle", "a monument", "a historic building"],
        "Airports and planes": ["an airport terminal", "an airplane", "the view from a plane window"],
        "Hotels": ["a hotel room", "a hotel lobby", "a resort with a pool"],
    },
    "Pets": {
        "Dogs": ["a dog", "a puppy", "a pet dog"],
        "Cats": ["a cat", "a kitten", "a pet cat"],
        "Other pets": ["a pet rabbit", "a pet bird in a cage", "a hamster", "fish in an aquarium"],
    },
    "Animals": {
        "Birds": ["a bird", "birds flying", "a bird on a branch"],
        "Wildlife": ["a wild animal", "an animal at the zoo", "a horse", "a cow", "an elephant"],
    },
    "Vehicles": {
        "Cars": ["a car", "a car parked on a street", "a car on the road"],
        "Bikes": ["a bicycle", "a motorbike", "a scooter"],
        "Trains and buses": ["a train", "a bus", "a tram"],
        "Boats": ["a boat", "a ship", "a sailing boat"],
    },
    "Home": {
        "Rooms": ["a bedroom", "a kitchen", "a living room", "the inside of a house"],
        "Furniture": ["a sofa", "a table and chairs", "furniture"],
    },
    "Sports": {
        "Sports": ["people playing a sport", "a sports match", "a stadium", "a football game",
                   "a cricket match"],
        "Fitness": ["a gym", "people exercising", "running", "yoga"],
    },
    "Art": {
        "Paintings and drawings": ["a painting", "a drawing", "artwork", "a sketch"],
        "Crafts": ["handmade crafts", "knitting", "pottery"],
    },
}

TEMPLATES = ["a photo of {}.", "{}."]


def phrases(text: str) -> list[str]:
    """A description written the ways the models were trained to read."""
    return [t.format(text) for t in TEMPLATES]


def flat() -> list[tuple[str, str, str]]:
    """(main, sub, description) for every description."""
    return [(m, s, d) for m, subs in TAXONOMY.items() for s, ds in subs.items() for d in ds]

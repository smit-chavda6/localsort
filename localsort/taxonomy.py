"""The folder list: main folders, each with subfolders.

Each subfolder is described by a few short phrases. The AI compares a photo with
every phrase; a subfolder scores halfway between its best-matching phrase and the
average of its phrases, and a main folder as the total of its subfolders.

After changing a description or template, run  python packaging/make_phrases.py
(it saves the descriptions' fingerprints so the app starts quickly).

Photos are filed as  Main/Sub/Year/photo.jpg.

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
                   "a family photo",
                   "several people standing together"],
        "Children": ["a photo of a child", "a photo of a baby", "kids playing"],
    },
    "Events": {
        "Birthdays": ["a birthday party", "a birthday cake with candles"],
        "Weddings": ["a wedding", "a bride and groom", "a wedding ceremony"],
        "Parties": ["people at a party", "a celebration", "a banquet hall with tables set for a party",
                    "people dancing at a party", "a nightclub", "a ballroom"],
        "Concerts": ["a concert", "a band playing music on stage", "a live performance on a stage",
                     "a stage with lights", "a musician performing"],
        "Festivals": ["a festival", "a religious festival", "festival lights and decorations"],
    },
    "Food": {
        "Meals": ["a plate of food", "a dish of food", "a home-cooked meal", "a bowl of food",
                  "a meal on a table", "a sandwich", "a salad"],
        "Desserts": ["a dessert", "a cake", "ice cream", "sweets and pastries",
                     "pancakes or waffles with syrup", "a slice of cake on a plate"],
        "Drinks": ["a cup of coffee", "a cup of tea", "a drink in a glass", "a cocktail"],
        "Restaurants": ["the inside of a restaurant", "a cafe", "people eating at a restaurant",
                        "a bar with bottles", "a cafeteria with tables", "a pub"],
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
        "Mountains": ["mountains", "a mountain landscape", "snowy mountain peaks",
                      "a mountain valley", "hills in the distance"],
        "Forests": ["a forest", "trees in a forest", "a path through the woods",
                    "a rainforest", "a trail through trees"],
        "Water": ["a lake", "a river", "a waterfall", "the sea from the shore",
                  "a stream with rocks", "a calm lake at sunset"],
        "Flowers and plants": ["flowers", "a close-up of a flower", "plants and leaves", "a garden"],
        "Sky": ["a sunset", "a sunrise", "the sky and clouds", "a night sky with stars",
                "dark storm clouds", "clouds from above"],
        "Fields": ["a grassy field", "a meadow", "farmland", "grass",
                   "a farm field with crops", "a pasture"],
    },
    "Travel": {
        "Beaches": ["a beach", "a sandy beach by the sea", "the coast",
                    "a sunset at the beach", "waves on the shore"],
        "Cities": ["a city street", "skyscrapers", "downtown buildings", "a busy city square",
                   "a narrow alley between buildings", "people crossing a street",
                   "a view over a city", "a tall building"],
        "Landmarks": ["a famous landmark", "a temple", "a castle", "a monument", "a historic building",
                      "ancient ruins", "a palace"],
        "Airports and planes": ["an airport terminal", "an airplane", "the view from a plane window",
                                "the inside of an airplane cabin", "a plane on a runway"],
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
        "Cars": ["a car", "a car parked on a street", "a car on the road",
                 "a car park full of cars", "a car show"],
        "Bikes": ["a bicycle", "a motorbike", "a scooter"],
        "Trains and buses": ["a train", "a bus", "a tram",
                             "a train station platform", "an underground station", "the inside of a bus or train"],
        "Boats": ["a boat", "a ship", "a sailing boat",
                  "a harbour with boats", "the deck of a boat"],
    },
    "Home": {
        "Rooms": ["a bedroom", "a kitchen", "a living room", "the inside of a house",
                  "a dining room"],
        "Furniture": ["a sofa", "a table and chairs", "furniture"],
    },
    "Sports": {
        "Sports": ["people playing a sport", "a sports match", "a stadium", "a football game",
                   "a cricket match",
                   "a sports field", "a basketball court", "a baseball stadium"],
        "Fitness": ["a gym", "people exercising", "running", "yoga"],
    },
    "Art": {
        "Paintings and drawings": ["a painting", "a drawing", "artwork", "a sketch"],
        "Crafts": ["handmade crafts", "knitting", "pottery"],
    },
}

TEMPLATES = ["a photo of {}.", "{}.", "a picture of {}.",
             "a snapshot of {} taken with a phone.", "this is a photo of {}."]


def phrases(text: str) -> list[str]:
    """A description written the ways the models were trained to read."""
    return [t.format(text) for t in TEMPLATES]


def flat() -> list[tuple[str, str, str]]:
    """(main, sub, description) for every description."""
    return [(m, s, d) for m, subs in TAXONOMY.items() for s, ds in subs.items() for d in ds]

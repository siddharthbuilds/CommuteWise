# Importance of each criterion in the overall rating (must sum to 1).
RATING_WEIGHTS = {
    "duration": 0.45,
    "expenditure": 0.25,
    "timedelay": 0.15,
    "carbonrate": 0.15,
}


# The delay model predicts the average delay, in seconds, of a typical ~20 km
# bus trip. Other modes are scaled relative to buses. These factors are
# engineering assumptions (rail and metro run on dedicated tracks, so they are
# less affected by traffic and weather); replace them if mode-specific delay
# data becomes available.
DELAY_REFERENCE_KM = 20
MODE_DELAY_FACTORS = {
    "bus": 1.0,
    "rail": 0.5,
    "metro": 0.3,
    "walk": 0.0,
}


class Routes:
    @classmethod
    def from_dict(cls, route_dict):
        return cls(
            mode=route_dict["mode"],
            stops=route_dict["stops"],
            segments=route_dict["segments"],
            duration=route_dict["duration"],
            distance=route_dict["distance"],
            carbonrate=route_dict["carbonrate"],
            expenditure=route_dict["expenditure"]
        )

    def get_timedelay(self):
        self.timedelay = 0

    def apply_delay(self, base_delay_seconds):
        """Set the expected delay (seconds) from the model's bus-trip prediction.

        Delay accumulates per segment in proportion to its distance and the
        mode's delay factor. Negative predictions (running early) are ignored.
        """
        base = max(base_delay_seconds, 0.0)
        self.timedelay = sum(
            base
            * MODE_DELAY_FACTORS.get(segment["mode"], 1.0)
            * (segment["distance"] / DELAY_REFERENCE_KM)
            for segment in self.segments
        )


    def get_rating(self, min_values, max_values):
        """Rate the route from 0 to 5 relative to the other candidate routes.

        Each criterion is min-max normalised (best route = 100, worst = 0; a tie
        counts as 100) and combined with RATING_WEIGHTS. Distance is not scored
        separately because it is already reflected in duration, cost and carbon.
        """
        current_values = {
            "duration": self.duration,
            "expenditure": self.expenditure,
            "timedelay": self.timedelay,
            "carbonrate": self.carbonrate,
        }
        score = 0
        for name, weight in RATING_WEIGHTS.items():
            low, high = min_values[name], max_values[name]
            if high == low:
                normalised = 100
            else:
                normalised = (high - current_values[name]) / (high - low) * 100
            score += normalised * weight
        self.rating = round(score / 20, 2)

    def add_badge(self,str):
        self.badges.append(str)
    
    def __init__(self,mode,stops,segments,duration,distance,carbonrate,expenditure):
        self.mode=mode
        self.stops=stops
        self.segments=segments
        self.duration=duration
        self.distance=distance
        self.carbonrate = carbonrate
        self.expenditure=expenditure
        self.badges=[]
        self.get_timedelay()
        

from kivy import GameManager, HoverBehavior, ServerTooltip, KivyJSONtoTextParser, LogToUI
from kivy.properties import StringProperty, BooleanProperty, NumericProperty

class CampaignScroll(ScrollView):
    border_on = BooleanProperty(False)

class LoLManager(GameManager):
    def build(self):
        container = super().build()
        panel = self.add_client_tab("LoL Connector", )
        print("Hey ! We are in the client !")
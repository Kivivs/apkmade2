import os
import random
import sqlite3
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.widget import Widget


def get_db_path():
    app = App.get_running_app()
    if app:
        return os.path.join(app.user_data_dir, 'snake_scores.db')
    return 'snake_scores.db'


class SnakePart(Widget):
    pass


class MenuScreen(Screen):
    pass


class RecordsScreen(Screen):
    records_list = ObjectProperty(None)

    def on_enter(self, *args):
        if not self.records_list:
            return

        self.records_list.clear_widgets()

        conn = sqlite3.connect(get_db_path())
        cursor = conn.cursor()
        cursor.execute(
            'SELECT id, score, date FROM scores ORDER BY score DESC LIMIT 10'
        )
        rows = cursor.fetchall()
        conn.close()

        for attempt_id, score, date in rows:
            clean_date = date.split('.')[0] if '.' in date else date
            text_line = f'Попытка №{attempt_id}: {score} очков ({clean_date})'
            label = Factory.Label(
                text=text_line,
                font_size=dp(16),
                size_hint_y=None,
                height=dp(40),
                color=(1, 1, 1, 1),
            )
            self.records_list.add_widget(label)


class GameScreen(Screen):
    game_widget = ObjectProperty(None)

    def on_enter(self, *args):
        Window.bind(on_key_down=self.on_key_down)
        Clock.schedule_once(lambda dt: self.game_widget.start_game(), 0.1)

    def on_leave(self, *args):
        Window.unbind(on_key_down=self.on_key_down)
        self.game_widget.cleanup()

    def on_key_down(self, window, key, scancode, codepoint, modifiers):
        return self.game_widget.handle_key(key, scancode)


class SnakeGame(Widget):
    score = NumericProperty(0)
    game_over = BooleanProperty(False)
    cell_size = NumericProperty(dp(20))
    snake_container = ObjectProperty(None)
    food_container = ObjectProperty(None)
    game_field = ObjectProperty(None)

    def __init__(self, **kwargs):
        self.snake_parts = []
        self.food = None
        self.direction = (1, 0)
        self.direction_changed = False
        self._game_started = False
        self._touch_start = None
        super().__init__(**kwargs)

    def init_db(self):
        conn = sqlite3.connect(get_db_path())
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                score INTEGER,
                date DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()

    def save_score(self):
        conn = sqlite3.connect(get_db_path())
        cursor = conn.cursor()
        cursor.execute('INSERT INTO scores (score) VALUES (?)', (self.score,))
        conn.commit()
        conn.close()

    def start_game(self):
        self.init_db()
        if not self._game_started:
            self._game_started = True
            self.reset_game()
            Clock.schedule_interval(self.update, 1 / 8.0)

    def reset_game(self):
        self.score = 0
        self.game_over = False
        self.snake_parts = []

        if self.snake_container:
            self.snake_container.clear_widgets()
        if self.food_container:
            self.food_container.clear_widgets()
        self.food = None

        field_w = self.game_field.width if self.game_field else Window.width
        field_h = (
            self.game_field.height
            if self.game_field
            else (Window.height - dp(50))
        )
        self.cell_size = max(dp(18), int(field_w // 20))

        cols = max(5, int(field_w // self.cell_size))
        rows = max(5, int(field_h // self.cell_size))

        start_x = (cols // 2) * self.cell_size
        start_y = (rows // 2) * self.cell_size

        head = SnakePart(size=(self.cell_size, self.cell_size))
        head.pos = (start_x, start_y)

        body = SnakePart(size=(self.cell_size, self.cell_size))
        body.pos = (start_x - self.cell_size, start_y)

        if self.snake_container:
            self.snake_container.add_widget(head)
            self.snake_parts.append(head)
            self.snake_container.add_widget(body)
            self.snake_parts.append(body)

        self.place_food()
        self.direction = (1, 0)
        self.direction_changed = False

    def place_food(self):
        field_w = self.game_field.width if self.game_field else Window.width
        field_h = (
            self.game_field.height
            if self.game_field
            else (Window.height - dp(50))
        )

        cols = max(1, int(field_w // self.cell_size))
        rows = max(1, int(field_h // self.cell_size))

        while True:
            x = random.randint(0, cols - 1) * self.cell_size
            y = random.randint(0, rows - 1) * self.cell_size
            if not any(
                abs(p.x - x) < 2 and abs(p.y - y) < 2 for p in self.snake_parts
            ):
                break

        if self.food_container:
            self.food_container.clear_widgets()

        self.food = Factory.SnakeFood(size=(self.cell_size, self.cell_size))
        self.food.pos = (x, y)
        self.food_container.add_widget(self.food)

    def change_direction(self, new_dx, new_dy):
        if self.direction_changed or self.game_over:
            return
        dx, dy = self.direction
        if (new_dx != 0 and dx == 0) or (new_dy != 0 and dy == 0):
            self.direction = (new_dx, new_dy)
            self.direction_changed = True

    def on_touch_down(self, touch):
        if super().on_touch_down(touch):
            return True
        self._touch_start = touch.pos
        return True

    def on_touch_move(self, touch):
        if super().on_touch_move(touch):
            return True
        if not self._touch_start or self.game_over:
            return False

        dx = touch.x - self._touch_start[0]
        dy = touch.y - self._touch_start[1]
        min_swipe = dp(20)

        if abs(dx) >= min_swipe or abs(dy) >= min_swipe:
            if abs(dx) > abs(dy):
                self.change_direction(1 if dx > 0 else -1, 0)
            else:
                self.change_direction(0, 1 if dy > 0 else -1)
            self._touch_start = touch.pos
        return True

    def on_touch_up(self, touch):
        if super().on_touch_up(touch):
            return True
        self._touch_start = None
        return True

    def handle_key(self, key, scancode):
        if scancode in (82, 26):
            self.change_direction(0, 1)
        elif scancode in (81, 22):
            self.change_direction(0, -1)
        elif scancode in (80, 4):
            self.change_direction(-1, 0)
        elif scancode in (79, 7):
            self.change_direction(1, 0)
        elif scancode == 21 and self.game_over:
            self.reset_game()
        elif scancode in (41, 27):
            self.cleanup()
            App.get_running_app().root.current = 'menu'
        return True

    def update(self, dt):
        if self.game_over or not self.snake_container or not self.food_container:
            return

        self.direction_changed = False
        dx, dy = self.direction
        if not self.snake_parts:
            return

        field_w = self.game_field.width if self.game_field else Window.width
        field_h = (
            self.game_field.height
            if self.game_field
            else (Window.height - dp(50))
        )

        head = self.snake_parts[0]
        new_x = head.x + dx * self.cell_size
        new_y = head.y + dy * self.cell_size

        if (
            new_x < 0
            or (new_x + self.cell_size) > field_w + 1
            or new_y < 0
            or (new_y + self.cell_size) > field_h + 1
        ):
            self.game_over = True
            self.save_score()
            return

        if any(
            abs(p.x - new_x) < 2 and abs(p.y - new_y) < 2
            for p in self.snake_parts
        ):
            self.game_over = True
            self.save_score()
            return

        new_head = SnakePart(size=(self.cell_size, self.cell_size))
        new_head.pos = (new_x, new_y)
        self.snake_container.add_widget(new_head)
        self.snake_parts.insert(0, new_head)

        if (
            self.food
            and abs(self.food.x - new_x) < 2
            and abs(self.food.y - new_y) < 2
        ):
            self.score += 10
            self.place_food()
        else:
            tail = self.snake_parts.pop()
            self.snake_container.remove_widget(tail)

    def cleanup(self):
        Clock.unschedule(self.update)
        self._game_started = False


class SnakeApp(App):

    def build(self):
        self.title = 'Snake'
        kv_path = os.path.join(os.path.dirname(__file__), 'snake.kv')
        Builder.load_file(kv_path)
        sm = ScreenManager()
        sm.add_widget(MenuScreen(name='menu'))
        sm.add_widget(GameScreen(name='game'))
        sm.add_widget(RecordsScreen(name='records'))
        return sm


if __name__ == '__main__':
    SnakeApp().run()

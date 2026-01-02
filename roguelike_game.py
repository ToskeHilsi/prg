#!/usr/bin/env python3
"""
ADVANCED 2D SIDE-SCROLLING ROGUELIKE
=====================================
A production-quality action roguelike with deep parkour mechanics, weapon variety,
procedural generation, and RPG progression.

CONTROLS:
    Movement: A/D or Arrow Keys
    Jump: W/Space (hold for higher jump)
    Wall Slide: Hold toward wall while airborne
    Dash: Shift (ground + air, has cooldown)
    Attack: Left Mouse Click
    Pause: ESC
    Restart: R (when dead)

FEATURES:
    - Advanced parkour (wall jump, wall slide, dash, ledge grab, momentum)
    - 6 unique weapon types with special traits
    - Smart enemy AI with telegraphed attacks
    - XP system with upgrade selection on level-up
    - Procedural level generation
    - Physics-based combat with knockback and hitstun
    - Screen shake and game feel polish

ARCHITECTURE:
    - Entity-Component-System inspired design
    - Modular systems (Physics, Combat, AI, Camera, Level Gen)
    - Data-driven weapons and upgrades
    - Clean separation of concerns
"""

import pygame
import math
import random
import sys
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict
from enum import Enum, auto

# Initialize Pygame
pygame.init()

# ============================================================================
# CONFIGURATION & CONSTANTS
# ============================================================================

class Config:
    """Centralized game configuration for easy tuning"""
    
    # Display
    SCREEN_WIDTH = 1280
    SCREEN_HEIGHT = 720
    FPS = 60
    TITLE = "Advanced Roguelike"
    
    # Physics
    GRAVITY = 0.6
    MAX_FALL_SPEED = 15
    GROUND_FRICTION = 0.82
    AIR_FRICTION = 0.96
    
    # Player Movement
    PLAYER_SPEED = 6.5
    PLAYER_ACCEL = 1.2
    PLAYER_JUMP_POWER = 13
    PLAYER_JUMP_MIN = 4
    PLAYER_WALL_JUMP_X = 10
    PLAYER_WALL_JUMP_Y = 12
    PLAYER_WALL_SLIDE_SPEED = 2
    PLAYER_DASH_SPEED = 20
    PLAYER_DASH_DURATION = 0.2
    PLAYER_DASH_COOLDOWN = 0.6
    PLAYER_SIZE = (32, 48)
    LEDGE_GRAB_RANGE = 15
    
    # Combat
    HIT_STUN_DURATION = 0.25
    IFRAME_DURATION = 0.6
    KNOCKBACK_DECAY = 0.88
    SCREEN_SHAKE_INTENSITY = 6
    SCREEN_SHAKE_DURATION = 0.12
    
    # Progression
    PLAYER_BASE_HEALTH = 100
    XP_TO_LEVEL_BASE = 40
    XP_LEVEL_SCALING = 1.4
    
    # Level Generation
    ROOM_WIDTH = 2000
    ROOM_HEIGHT = 1000
    PLATFORM_MIN_WIDTH = 120
    PLATFORM_MAX_WIDTH = 320
    PLATFORM_HEIGHT = 20
    NUM_PLATFORMS = 14
    KILL_PLANE_Y = 1200  # Entities below this die
    
    # Camera
    CAMERA_SMOOTHNESS = 0.1
    CAMERA_LOOKAHEAD = 50
    
    # Colors
    BG_COLOR = (10, 14, 39)
    PLATFORM_COLOR = (45, 64, 89)
    PLAYER_COLOR = (255, 107, 107)
    ENEMY_COLOR = (78, 205, 196)
    ELITE_COLOR = (255, 230, 109)
    UI_COLOR = (255, 255, 255)
    HEALTH_COLOR = (255, 107, 107)
    XP_COLOR = (78, 205, 196)
    ATTACK_COLOR = (255, 200, 50)
    DASH_TRAIL_COLOR = (255, 255, 255)


# ============================================================================
# UTILITY CLASSES
# ============================================================================

@dataclass
class Vec2:
    """2D Vector for physics"""
    x: float = 0.0
    y: float = 0.0
    
    def __add__(self, other):
        return Vec2(self.x + other.x, self.y + other.y)
    
    def __sub__(self, other):
        return Vec2(self.x - other.x, self.y - other.y)
    
    def __mul__(self, scalar):
        return Vec2(self.x * scalar, self.y * scalar)
    
    def length(self):
        return math.sqrt(self.x**2 + self.y**2)
    
    def normalize(self):
        l = self.length()
        if l > 0:
            return Vec2(self.x / l, self.y / l)
        return Vec2(0, 0)
    
    def distance_to(self, other):
        return math.sqrt((self.x - other.x)**2 + (self.y - other.y)**2)
    
    def tuple(self):
        return (int(self.x), int(self.y))


class Rect:
    """Simple rectangle for collision"""
    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
    
    def collides_with(self, other):
        return (self.x < other.x + other.width and
                self.x + self.width > other.x and
                self.y < other.y + other.height and
                self.y + self.height > other.y)
    
    def center(self):
        return Vec2(self.x + self.width / 2, self.y + self.height / 2)
    
    def to_pygame_rect(self):
        return pygame.Rect(int(self.x), int(self.y), int(self.width), int(self.height))


# ============================================================================
# WEAPON SYSTEM
# ============================================================================

class WeaponType(Enum):
    SWORD = auto()
    DAGGER = auto()
    GREATSWORD = auto()
    SPEAR = auto()
    HAMMER = auto()
    WHIP = auto()
    AXE = auto()
    SCYTHE = auto()
    KATANA = auto()
    DUAL_BLADES = auto()
    FLAIL = auto()
    LANCE = auto()


@dataclass
class Weapon:
    """Data-driven weapon configuration"""
    name: str
    weapon_type: WeaponType
    damage: float
    attack_speed: float  # attacks per second
    range: float
    knockback: float
    combo_length: int = 3
    
    # Special traits
    crit_chance: float = 0.1
    crit_mult: float = 2.0
    lifesteal: float = 0.0
    armor_break: float = 0.0
    bleed_chance: float = 0.0
    stun_chance: float = 0.0
    
    # Visual
    color: Tuple = (255, 255, 255)
    swing_arc: float = 90  # degrees


# Weapon Database
WEAPONS = {
    WeaponType.SWORD: Weapon(
        "Longsword", WeaponType.SWORD, 20, 2.5, 50, 4,
        combo_length=3, color=(192, 192, 192)
    ),
    WeaponType.DAGGER: Weapon(
        "Shadow Dagger", WeaponType.DAGGER, 12, 4.5, 35, 2,
        combo_length=4, crit_chance=0.3, crit_mult=2.5, color=(139, 69, 19)
    ),
    WeaponType.GREATSWORD: Weapon(
        "Greatsword", WeaponType.GREATSWORD, 45, 1.0, 75, 12,
        combo_length=2, color=(105, 105, 105)
    ),
    WeaponType.SPEAR: Weapon(
        "War Spear", WeaponType.SPEAR, 25, 2.0, 90, 6,
        combo_length=2, color=(139, 115, 85)
    ),
    WeaponType.HAMMER: Weapon(
        "Warhammer", WeaponType.HAMMER, 40, 1.2, 60, 10,
        combo_length=2, stun_chance=0.35, armor_break=0.5, color=(160, 82, 45)
    ),
    WeaponType.WHIP: Weapon(
        "Chain Whip", WeaponType.WHIP, 18, 3.0, 110, 3,
        combo_length=3, bleed_chance=0.25, color=(139, 0, 0)
    ),
    WeaponType.AXE: Weapon(
        "Battle Axe", WeaponType.AXE, 38, 1.5, 65, 9,
        combo_length=2, crit_chance=0.2, armor_break=0.3, color=(184, 134, 11)
    ),
    WeaponType.SCYTHE: Weapon(
        "Death Scythe", WeaponType.SCYTHE, 32, 1.8, 95, 5,
        combo_length=3, crit_chance=0.25, bleed_chance=0.4, color=(75, 0, 130)
    ),
    WeaponType.KATANA: Weapon(
        "Katana", WeaponType.KATANA, 28, 3.5, 55, 3,
        combo_length=4, crit_chance=0.35, crit_mult=2.2, color=(220, 20, 60)
    ),
    WeaponType.DUAL_BLADES: Weapon(
        "Dual Blades", WeaponType.DUAL_BLADES, 15, 5.0, 40, 2,
        combo_length=6, crit_chance=0.2, color=(70, 130, 180)
    ),
    WeaponType.FLAIL: Weapon(
        "Spiked Flail", WeaponType.FLAIL, 35, 1.3, 80, 11,
        combo_length=2, stun_chance=0.25, bleed_chance=0.3, color=(169, 169, 169)
    ),
    WeaponType.LANCE: Weapon(
        "Knight's Lance", WeaponType.LANCE, 42, 1.1, 120, 15,
        combo_length=1, crit_chance=0.15, color=(255, 215, 0)
    ),
}


# ============================================================================
# UPGRADE SYSTEM
# ============================================================================

class UpgradeType(Enum):
    DAMAGE = auto()
    ATTACK_SPEED = auto()
    CRIT = auto()
    LIFESTEAL = auto()
    DASH_CHARGE = auto()
    MOVE_SPEED = auto()
    WALL_POWER = auto()
    FIRE = auto()
    POISON = auto()
    LIGHTNING = auto()
    HEALTH = auto()
    ARMOR = auto()
    KNOCKBACK = auto()
    COMBO = auto()
    JUMP_POWER = auto()
    DOUBLE_JUMP = auto()
    WEAPON_RANGE = auto()
    BERSERKER = auto()
    GLASS_CANNON = auto()
    TANK = auto()


@dataclass
class Upgrade:
    """Individual upgrade definition"""
    upgrade_type: UpgradeType
    name: str
    description: str
    stat_changes: Dict[str, float]


# Upgrade Pool
UPGRADE_POOL = [
    # Damage upgrades
    Upgrade(UpgradeType.DAMAGE, "Power Strike", "+30% Damage", {"damage_mult": 0.3}),
    Upgrade(UpgradeType.DAMAGE, "Brutal Force", "+60% Damage", {"damage_mult": 0.6}),
    Upgrade(UpgradeType.DAMAGE, "Overwhelming Power", "+100% Damage", {"damage_mult": 1.0}),
    
    # Attack speed upgrades
    Upgrade(UpgradeType.ATTACK_SPEED, "Swift Strikes", "+35% Attack Speed", {"attack_speed_mult": 0.35}),
    Upgrade(UpgradeType.ATTACK_SPEED, "Rapid Assault", "+60% Attack Speed", {"attack_speed_mult": 0.6}),
    
    # Critical upgrades
    Upgrade(UpgradeType.CRIT, "Precision", "+20% Crit Chance", {"crit_bonus": 0.2}),
    Upgrade(UpgradeType.CRIT, "Deadly Strikes", "+35% Crit Chance", {"crit_bonus": 0.35}),
    
    # Sustain upgrades
    Upgrade(UpgradeType.LIFESTEAL, "Vampiric", "+15% Lifesteal", {"lifesteal": 0.15}),
    Upgrade(UpgradeType.LIFESTEAL, "Blood Drinker", "+30% Lifesteal", {"lifesteal": 0.3}),
    
    # Mobility upgrades
    Upgrade(UpgradeType.DASH_CHARGE, "Shadow Step", "+1 Dash Charge", {"max_dashes": 1.0}),
    Upgrade(UpgradeType.MOVE_SPEED, "Agility", "+30% Move Speed", {"move_speed_mult": 0.3}),
    Upgrade(UpgradeType.MOVE_SPEED, "Swift Runner", "+60% Move Speed", {"move_speed_mult": 0.6}),
    Upgrade(UpgradeType.WALL_POWER, "Wall Master", "+40% Wall Jump", {"wall_jump_mult": 0.4}),
    Upgrade(UpgradeType.JUMP_POWER, "Spring Legs", "+25% Jump Power", {"jump_power_mult": 0.25}),
    
    # Elemental upgrades
    Upgrade(UpgradeType.FIRE, "Flame Weapon", "Attacks burn (25 DOT)", {"fire_damage": 25.0}),
    Upgrade(UpgradeType.POISON, "Poison Edge", "Attacks poison (18 DOT)", {"poison_damage": 18.0}),
    Upgrade(UpgradeType.LIGHTNING, "Shock Touch", "Attacks electrify (15 DOT)", {"lightning_damage": 15.0}),
    
    # Defense upgrades
    Upgrade(UpgradeType.HEALTH, "Vitality", "+35 Max Health", {"max_health": 35.0}),
    Upgrade(UpgradeType.HEALTH, "Fortitude", "+70 Max Health", {"max_health": 70.0}),
    Upgrade(UpgradeType.ARMOR, "Iron Skin", "+12% Damage Reduction", {"armor": 0.12}),
    Upgrade(UpgradeType.ARMOR, "Steel Body", "+25% Damage Reduction", {"armor": 0.25}),
    
    # Weapon modifiers
    Upgrade(UpgradeType.KNOCKBACK, "Forceful Blows", "+50% Knockback", {"knockback_mult": 0.5}),
    Upgrade(UpgradeType.WEAPON_RANGE, "Extended Reach", "+30% Weapon Range", {"weapon_range_mult": 0.3}),
    
    # High-risk/reward upgrades
    Upgrade(UpgradeType.BERSERKER, "Berserker", "+80% DMG, -20% Health", 
            {"damage_mult": 0.8, "max_health": -20.0}),
    Upgrade(UpgradeType.GLASS_CANNON, "Glass Cannon", "+150% DMG, -40% Health [RISKY!]", 
            {"damage_mult": 1.5, "max_health": -40.0}),
    Upgrade(UpgradeType.TANK, "Tank", "+100 Health, -30% Move Speed", 
            {"max_health": 100.0, "move_speed_mult": -0.3}),
]

# Special weapon upgrades (only offered as weapon swaps)
WEAPON_UPGRADES = {
    weapon_type: Upgrade(
        UpgradeType.COMBO,  # Using COMBO as weapon upgrade type
        f"Find {weapon.name}",
        f"{weapon.name} ({int(weapon.damage)} DMG, {weapon.attack_speed:.1f} APS)",
        {"weapon_type": weapon_type}
    )
    for weapon_type, weapon in WEAPONS.items()
}


# ============================================================================
# PARTICLE SYSTEM
# ============================================================================

class Particle:
    """Simple particle for visual effects"""
    def __init__(self, x, y, vx, vy, color, lifetime):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.color = color
        self.lifetime = lifetime
        self.max_lifetime = lifetime
        self.size = random.randint(2, 5)
    
    def update(self, dt):
        self.x += self.vx
        self.y += self.vy
        self.vy += 0.3  # Gravity
        self.lifetime -= dt
        return self.lifetime > 0
    
    def draw(self, screen, camera_offset):
        if self.lifetime > 0:
            alpha = int(255 * (self.lifetime / self.max_lifetime))
            alpha = max(0, min(255, alpha))  # Clamp to valid range
            size = max(1, int(self.size * (self.lifetime / self.max_lifetime)))
            x = int(self.x - camera_offset.x)
            y = int(self.y - camera_offset.y)
            
            # Create surface with alpha
            surf = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
            color_with_alpha = (self.color[0], self.color[1], self.color[2], alpha)
            pygame.draw.circle(surf, color_with_alpha, (size, size), size)
            screen.blit(surf, (x - size, y - size))


class ParticleSystem:
    """Manages all particles"""
    def __init__(self):
        self.particles = []
    
    def emit(self, x, y, color, count=10, speed=3):
        """Emit particles"""
        for _ in range(count):
            angle = random.uniform(0, math.pi * 2)
            speed_var = random.uniform(0.5, 1.5) * speed
            vx = math.cos(angle) * speed_var
            vy = math.sin(angle) * speed_var
            lifetime = random.uniform(0.3, 0.8)
            self.particles.append(Particle(x, y, vx, vy, color, lifetime))
    
    def update(self, dt):
        self.particles = [p for p in self.particles if p.update(dt)]
    
    def draw(self, screen, camera_offset):
        for particle in self.particles:
            particle.draw(screen, camera_offset)


# ============================================================================
# ENTITY BASE CLASS
# ============================================================================

class Entity:
    """Base class for all game entities"""
    
    def __init__(self, x, y, width, height):
        self.pos = Vec2(x, y)
        self.vel = Vec2(0, 0)
        self.width = width
        self.height = height
        
        # Physics
        self.grounded = False
        self.on_wall = False
        self.wall_direction = 0
        
        # Combat
        self.health = 100
        self.max_health = 100
        self.alive = True
        self.iframe_timer = 0
        self.hit_stun_timer = 0
        self.knockback = Vec2(0, 0)
        
    def get_rect(self):
        return Rect(self.pos.x, self.pos.y, self.width, self.height)
    
    def get_center(self):
        return Vec2(self.pos.x + self.width / 2, self.pos.y + self.height / 2)
    
    def take_damage(self, damage, knockback_vec=None):
        if self.iframe_timer > 0:
            return False
        
        self.health -= damage
        self.iframe_timer = Config.IFRAME_DURATION
        self.hit_stun_timer = Config.HIT_STUN_DURATION
        
        if knockback_vec:
            self.knockback = knockback_vec
        
        if self.health <= 0:
            self.alive = False
            self.health = 0
        
        return True
    
    def update(self, dt):
        # Update timers
        if self.iframe_timer > 0:
            self.iframe_timer -= dt
        if self.hit_stun_timer > 0:
            self.hit_stun_timer -= dt
        
        # Apply knockback
        if self.knockback.length() > 0.1:
            self.vel.x += self.knockback.x
            self.vel.y += self.knockback.y
            self.knockback.x *= Config.KNOCKBACK_DECAY
            self.knockback.y *= Config.KNOCKBACK_DECAY
        else:
            self.knockback = Vec2(0, 0)


# ============================================================================
# PLAYER CLASS
# ============================================================================

class PlayerState(Enum):
    IDLE = auto()
    RUNNING = auto()
    JUMPING = auto()
    FALLING = auto()
    WALL_SLIDING = auto()
    DASHING = auto()
    ATTACKING = auto()
    LEDGE_GRAB = auto()


class Player(Entity):
    """Player with advanced parkour mechanics"""
    
    def __init__(self, x, y):
        super().__init__(x, y, Config.PLAYER_SIZE[0], Config.PLAYER_SIZE[1])
        
        self.max_health = Config.PLAYER_BASE_HEALTH
        self.health = self.max_health
        
        # Movement state
        self.state = PlayerState.IDLE
        self.facing_right = True
        self.can_wall_jump = False
        
        # Jump mechanics
        self.jump_held = False
        self.coyote_time = 0.15
        self.coyote_timer = 0
        
        # Dash
        self.max_dashes = 1
        self.dash_charges = self.max_dashes
        self.dash_timer = 0
        self.dash_cooldown_timer = 0
        self.dash_dir = Vec2(0, 0)
        
        # Ledge grab
        self.ledge_grabbing = False
        
        # Combat
        self.weapon = WEAPONS[WeaponType.SWORD]
        self.attack_timer = 0
        self.combo_index = 0
        self.combo_window = 0
        self.attack_angle = 0
        
        # Progression
        self.level = 1
        self.xp = 0
        self.xp_to_next = Config.XP_TO_LEVEL_BASE
        
        # Stat modifiers (from upgrades)
        self.damage_mult = 1.0
        self.attack_speed_mult = 1.0
        self.move_speed_mult = 1.0
        self.wall_jump_mult = 1.0
        self.jump_power_mult = 1.0
        self.crit_bonus = 0.0
        self.lifesteal = 0.0
        self.armor = 0.0
        self.fire_damage = 0.0
        self.poison_damage = 0.0
        self.lightning_damage = 0.0
        self.knockback_mult = 1.0
        self.weapon_range_mult = 1.0
        
        # Visual effects
        self.dash_trail = []
    
    def handle_input(self, keys, mouse_pos, mouse_pressed):
        """Process player input"""
        
        if self.hit_stun_timer > 0:
            return
        
        # Horizontal movement
        if self.state != PlayerState.DASHING:
            move_x = 0
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                move_x -= 1
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                move_x += 1
            
            if move_x != 0:
                self.facing_right = move_x > 0
                target_speed = Config.PLAYER_SPEED * (1 + self.move_speed_mult)
                self.vel.x += move_x * Config.PLAYER_ACCEL
                self.vel.x = max(-target_speed, min(target_speed, self.vel.x))
        
        # Jump
        jump_pressed = keys[pygame.K_w] or keys[pygame.K_SPACE] or keys[pygame.K_UP]
        
        if jump_pressed and not self.jump_held:
            self.jump_held = True
            
            if self.ledge_grabbing:
                # Climb from ledge
                self.vel.y = -Config.PLAYER_JUMP_POWER * 0.8
                self.pos.y -= 5
                self.ledge_grabbing = False
            elif self.can_wall_jump and self.on_wall:
                # Wall jump
                self.vel.x = self.wall_direction * Config.PLAYER_WALL_JUMP_X * (1 + self.wall_jump_mult)
                self.vel.y = -Config.PLAYER_WALL_JUMP_Y * (1 + self.wall_jump_mult)
                self.on_wall = False
                self.can_wall_jump = False
                self.dash_charges = self.max_dashes
            elif self.grounded or self.coyote_timer > 0:
                # Normal jump
                self.vel.y = -Config.PLAYER_JUMP_POWER * (1 + self.jump_power_mult)
                self.grounded = False
        
        if not jump_pressed:
            if self.jump_held and self.vel.y < -Config.PLAYER_JUMP_MIN:
                # Variable jump height
                self.vel.y = -Config.PLAYER_JUMP_MIN
            self.jump_held = False
        
        # Wall slide
        if self.on_wall and not self.grounded:
            if keys[pygame.K_DOWN] or keys[pygame.K_s]:
                self.vel.y = min(self.vel.y, Config.PLAYER_WALL_SLIDE_SPEED * 2)
            else:
                self.vel.y = min(self.vel.y, Config.PLAYER_WALL_SLIDE_SPEED)
            self.state = PlayerState.WALL_SLIDING
            self.can_wall_jump = True
        
        # Dash
        if keys[pygame.K_LSHIFT] and self.dash_charges > 0 and self.dash_cooldown_timer <= 0:
            if self.state != PlayerState.DASHING:
                self.start_dash()
        
        # Attack
        if mouse_pressed and self.attack_timer <= 0 and self.state != PlayerState.DASHING:
            self.start_attack(mouse_pos)
    
    def start_dash(self):
        """Initiate dash"""
        dash_dir = Vec2(1 if self.facing_right else -1, 0)
        self.dash_dir = dash_dir
        self.dash_timer = Config.PLAYER_DASH_DURATION
        self.dash_cooldown_timer = Config.PLAYER_DASH_COOLDOWN
        self.dash_charges -= 1
        self.state = PlayerState.DASHING
        self.iframe_timer = Config.PLAYER_DASH_DURATION  # I-frames during dash
        self.dash_trail = []
    
    def start_attack(self, mouse_pos):
        """Initiate attack"""
        attack_speed = self.weapon.attack_speed * (1 + self.attack_speed_mult)
        self.attack_timer = 1.0 / attack_speed
        
        # Calculate attack angle toward mouse
        center = self.get_center()
        dx = mouse_pos[0] - center.x
        dy = mouse_pos[1] - center.y
        self.attack_angle = math.atan2(dy, dx)
        
        # Combo management
        if self.combo_window > 0:
            self.combo_index = (self.combo_index + 1) % self.weapon.combo_length
        else:
            self.combo_index = 0
        
        self.combo_window = 0.5
        self.state = PlayerState.ATTACKING
    
    def gain_xp(self, amount):
        """Add XP and check for level up"""
        self.xp += amount
        if self.xp >= self.xp_to_next:
            return True
        return False
    
    def level_up(self):
        """Level up and reset XP"""
        self.level += 1
        self.xp = 0
        self.xp_to_next = int(Config.XP_TO_LEVEL_BASE * (Config.XP_LEVEL_SCALING ** (self.level - 1)))
    
    def apply_upgrade(self, upgrade):
        """Apply upgrade to player stats"""
        for stat, value in upgrade.stat_changes.items():
            if stat == "weapon_type":
                # Change weapon
                self.weapon = WEAPONS[value]
            elif hasattr(self, stat):
                current = getattr(self, stat)
                new_value = current + value
                
                # Prevent max_health from going below 1
                if stat == "max_health":
                    new_value = max(1, new_value)
                
                setattr(self, stat, new_value)
        
        # Ensure current health doesn't exceed new max health
        self.health = min(self.max_health, self.health)
        
        # Heal on level up (but not below 1 health)
        heal_amount = 25
        self.health = min(self.max_health, max(1, self.health + heal_amount))
    
    def update(self, dt):
        """Update player state"""
        super().update(dt)
        
        # Update timers
        if self.attack_timer > 0:
            self.attack_timer -= dt
        if self.combo_window > 0:
            self.combo_window -= dt
        if self.dash_cooldown_timer > 0:
            self.dash_cooldown_timer -= dt
        
        # Coyote time
        if self.grounded:
            self.coyote_timer = self.coyote_time
        elif self.coyote_timer > 0:
            self.coyote_timer -= dt
        
        # Dash
        if self.dash_timer > 0:
            self.dash_timer -= dt
            self.vel = Vec2(self.dash_dir.x * Config.PLAYER_DASH_SPEED, 0)
            # Add to trail
            self.dash_trail.append((self.pos.x, self.pos.y, 0.1))
            if self.dash_timer <= 0:
                self.vel.x *= 0.5
                self.state = PlayerState.FALLING  # Exit dash state immediately
        
        # Update dash trail
        self.dash_trail = [(x, y, t - dt) for x, y, t in self.dash_trail if t > 0]
        
        # Restore dashes on ground
        if self.grounded and self.dash_charges < self.max_dashes:
            self.dash_charges = self.max_dashes
        
        # Update state
        if self.state != PlayerState.DASHING and self.state != PlayerState.ATTACKING:
            if self.ledge_grabbing:
                self.state = PlayerState.LEDGE_GRAB
            elif not self.grounded:
                if self.on_wall:
                    self.state = PlayerState.WALL_SLIDING
                elif self.vel.y < 0:
                    self.state = PlayerState.JUMPING
                else:
                    self.state = PlayerState.FALLING
            elif abs(self.vel.x) > 0.5:
                self.state = PlayerState.RUNNING
            else:
                self.state = PlayerState.IDLE
        elif self.state == PlayerState.ATTACKING and self.attack_timer <= 0:
            # Exit attacking state when attack finishes
            self.state = PlayerState.IDLE
    
    def draw(self, screen, camera_offset):
        """Draw player"""
        x = int(self.pos.x - camera_offset.x)
        y = int(self.pos.y - camera_offset.y)
        
        # Draw dash trail
        for tx, ty, alpha_timer in self.dash_trail:
            trail_x = int(tx - camera_offset.x)
            trail_y = int(ty - camera_offset.y)
            alpha = int(255 * (alpha_timer / 0.1))
            alpha = max(0, min(255, alpha))  # Clamp alpha to valid range
            surf = pygame.Surface((int(self.width), int(self.height)), pygame.SRCALPHA)
            color_with_alpha = (Config.DASH_TRAIL_COLOR[0], Config.DASH_TRAIL_COLOR[1], 
                              Config.DASH_TRAIL_COLOR[2], alpha)
            pygame.draw.rect(surf, color_with_alpha, (0, 0, int(self.width), int(self.height)))
            screen.blit(surf, (trail_x, trail_y))
        
        # Flash when hit
        color = Config.PLAYER_COLOR
        if self.iframe_timer > 0 and int(self.iframe_timer * 20) % 2:
            color = (255, 255, 255)
        
        # Draw player body
        pygame.draw.rect(screen, color, (x, y, self.width, self.height))
        
        # Draw direction indicator
        direction = 1 if self.facing_right else -1
        indicator_points = [
            (x + self.width / 2 + direction * 15, y + self.height / 2),
            (x + self.width / 2 + direction * 25, y + self.height / 2 - 5),
            (x + self.width / 2 + direction * 25, y + self.height / 2 + 5)
        ]
        pygame.draw.polygon(screen, (255, 255, 255), indicator_points)
        
        # Draw attack arc
        if self.attack_timer > 0:
            center_x = x + self.width / 2
            center_y = y + self.height / 2
            
            weapon_range = self.weapon.range * (1 + self.weapon_range_mult)
            end_x = center_x + math.cos(self.attack_angle) * weapon_range
            end_y = center_y + math.sin(self.attack_angle) * weapon_range
            
            pygame.draw.line(screen, self.weapon.color, (center_x, center_y), (end_x, end_y), 5)
            
            # Draw attack arc
            arc_rect = pygame.Rect(center_x - weapon_range, center_y - weapon_range,
                                  weapon_range * 2, weapon_range * 2)
            start_angle = self.attack_angle - math.radians(self.weapon.swing_arc / 2)
            end_angle = self.attack_angle + math.radians(self.weapon.swing_arc / 2)
            
            # Draw arc segments
            segments = 10
            for i in range(segments):
                t = i / segments
                angle = start_angle + (end_angle - start_angle) * t
                px = center_x + math.cos(angle) * weapon_range
                py = center_y + math.sin(angle) * weapon_range
                pygame.draw.circle(screen, Config.ATTACK_COLOR, (int(px), int(py)), 3)


# ============================================================================
# ENEMY SYSTEM
# ============================================================================

class EnemyType(Enum):
    GRUNT = auto()
    RUSHER = auto()
    HEAVY = auto()
    RANGED = auto()
    ELITE = auto()


@dataclass
class EnemyStats:
    """Enemy configuration"""
    name: str
    health: int
    damage: int
    speed: float
    attack_range: float
    attack_cooldown: float
    aggro_range: float
    xp_value: int
    color: Tuple
    size: Tuple = (35, 45)


ENEMY_TYPES = {
    EnemyType.GRUNT: EnemyStats(
        "Grunt", 40, 8, 3, 45, 1.2, 250, 8, Config.ENEMY_COLOR
    ),
    EnemyType.RUSHER: EnemyStats(
        "Rusher", 25, 12, 6, 35, 0.9, 350, 12, (255, 107, 157)
    ),
    EnemyType.HEAVY: EnemyStats(
        "Heavy", 90, 20, 2, 55, 2.2, 200, 20, (196, 69, 105)
    ),
    EnemyType.RANGED: EnemyStats(
        "Archer", 35, 10, 2.5, 180, 1.8, 450, 16, (120, 111, 166)
    ),
    EnemyType.ELITE: EnemyStats(
        "Elite", 150, 25, 4, 60, 1.4, 350, 40, Config.ELITE_COLOR, (40, 55)
    ),
}


class Enemy(Entity):
    """AI-driven enemy"""
    
    def __init__(self, x, y, enemy_type):
        self.stats = ENEMY_TYPES[enemy_type]
        super().__init__(x, y, self.stats.size[0], self.stats.size[1])
        
        self.enemy_type = enemy_type
        self.max_health = self.stats.health
        self.health = self.max_health
        self.color = self.stats.color
        
        # AI
        self.target = None
        self.patrol_dir = random.choice([-1, 1])
        self.attack_timer = 0
        self.aggro_timer = 0
        self.windup_timer = 0
    
    def update_ai(self, player, dt):
        """AI behavior"""
        if self.hit_stun_timer > 0:
            return
        
        dist = self.get_center().distance_to(player.get_center())
        
        # Aggro
        if dist < self.stats.aggro_range:
            self.target = player
            self.aggro_timer = 3.0
        elif self.aggro_timer > 0:
            self.aggro_timer -= dt
            if self.aggro_timer <= 0:
                self.target = None
        
        # Attack timer
        if self.attack_timer > 0:
            self.attack_timer -= dt
        
        # Behavior
        if self.target and self.target.alive:
            self._chase_target(dt)
        else:
            self._patrol(dt)
    
    def _chase_target(self, dt):
        """Chase player"""
        player_center = self.target.get_center()
        self_center = self.get_center()
        
        dx = player_center.x - self_center.x
        dist = abs(dx)
        
        if dist > self.stats.attack_range:
            direction = 1 if dx > 0 else -1
            self.vel.x = direction * self.stats.speed
        else:
            self.vel.x *= 0.5
            
            if self.attack_timer <= 0:
                self.attack_timer = self.stats.attack_cooldown
                self.windup_timer = 0.35  # Telegraph
    
    def _patrol(self, dt):
        """Patrol"""
        self.vel.x = self.patrol_dir * self.stats.speed * 0.5
        
        if random.random() < 0.01:
            self.patrol_dir *= -1
    
    def get_attack_hitbox(self):
        """Get attack hitbox if attacking"""
        if 0 < self.windup_timer <= 0.15:  # Active frames
            center = self.get_center()
            return Rect(
                center.x - self.stats.attack_range / 2,
                center.y - 25,
                self.stats.attack_range,
                50
            )
        return None
    
    def update(self, dt):
        super().update(dt)
        if self.windup_timer > 0:
            self.windup_timer -= dt
    
    def draw(self, screen, camera_offset):
        """Draw enemy"""
        x = int(self.pos.x - camera_offset.x)
        y = int(self.pos.y - camera_offset.y)
        
        # Flash when hit
        color = self.color
        if self.iframe_timer > 0 and int(self.iframe_timer * 20) % 2:
            color = (255, 255, 255)
        
        # Draw enemy body
        pygame.draw.rect(screen, color, (x, y, self.width, self.height))
        
        # Draw health bar
        health_pct = self.health / self.max_health
        bar_width = self.width
        bar_height = 4
        
        pygame.draw.rect(screen, (50, 50, 50), (x, y - 8, bar_width, bar_height))
        pygame.draw.rect(screen, Config.HEALTH_COLOR, 
                        (x, y - 8, int(bar_width * health_pct), bar_height))
        
        # Draw attack telegraph
        if 0 < self.windup_timer < 0.35:
            # Red flash
            pygame.draw.rect(screen, (255, 0, 0), (x - 5, y - 5, self.width + 10, self.height + 10), 3)


# ============================================================================
# ENVIRONMENT
# ============================================================================

class Platform:
    """Static platform"""
    def __init__(self, x, y, width, height=Config.PLATFORM_HEIGHT):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.color = Config.PLATFORM_COLOR
    
    def get_rect(self):
        return Rect(self.x, self.y, self.width, self.height)
    
    def draw(self, screen, camera_offset):
        x = int(self.x - camera_offset.x)
        y = int(self.y - camera_offset.y)
        pygame.draw.rect(screen, self.color, (x, y, self.width, self.height))
        # Add some visual detail
        pygame.draw.line(screen, (60, 80, 110), (x, y), (x + self.width, y), 2)


class LevelGenerator:
    """Procedural level generation"""
    
    @staticmethod
    def generate_room(difficulty):
        """Generate platforms and enemies"""
        platforms = []
        enemies = []
        
        # Floor
        platforms.append(Platform(0, Config.ROOM_HEIGHT - 60, Config.ROOM_WIDTH, 60))
        
        # Generate platforms
        for i in range(Config.NUM_PLATFORMS):
            width = random.randint(Config.PLATFORM_MIN_WIDTH, Config.PLATFORM_MAX_WIDTH)
            x = random.randint(50, Config.ROOM_WIDTH - width - 50)
            y = random.randint(120, Config.ROOM_HEIGHT - 180)
            
            # Check overlap
            overlap = False
            for p in platforms:
                if abs(p.x - x) < width + 80 and abs(p.y - y) < 80:
                    overlap = True
                    break
            
            if not overlap:
                platforms.append(Platform(x, y, width))
        
        # Spawn enemies
        enemy_count = min(3 + difficulty, 7)
        for i in range(enemy_count):
            plat = random.choice(platforms[1:] if len(platforms) > 1 else platforms)
            
            # Select enemy type based on difficulty
            if difficulty < 2:
                enemy_type = random.choice([EnemyType.GRUNT, EnemyType.RUSHER])
            elif difficulty < 5:
                enemy_type = random.choice([EnemyType.GRUNT, EnemyType.RUSHER, 
                                          EnemyType.HEAVY, EnemyType.RANGED])
            else:
                if random.random() < 0.15:
                    enemy_type = EnemyType.ELITE
                else:
                    enemy_type = random.choice(list(EnemyType)[:-1])
            
            x = plat.x + plat.width / 2
            y = plat.y - 50
            enemies.append(Enemy(x, y, enemy_type))
        
        return platforms, enemies


# ============================================================================
# PHYSICS ENGINE
# ============================================================================

class PhysicsEngine:
    """Handles collision and physics"""
    
    @staticmethod
    def apply_gravity(entity, dt):
        """Apply gravity"""
        # Check if entity is dashing (only players can dash)
        is_dashing = hasattr(entity, 'state') and entity.state == PlayerState.DASHING
        
        if not entity.grounded and not is_dashing:
            entity.vel.y += Config.GRAVITY
            entity.vel.y = min(entity.vel.y, Config.MAX_FALL_SPEED)
    
    @staticmethod
    def apply_friction(entity):
        """Apply friction"""
        if entity.grounded:
            entity.vel.x *= Config.GROUND_FRICTION
        else:
            entity.vel.x *= Config.AIR_FRICTION
    
    @staticmethod
    def resolve_collisions(entity, platforms):
        """Resolve collisions with platforms"""
        entity.grounded = False
        entity.on_wall = False
        
        # Move entity
        entity.pos.x += entity.vel.x
        entity.pos.y += entity.vel.y
        
        entity_rect = entity.get_rect()
        
        # Check platforms
        for platform in platforms:
            plat_rect = platform.get_rect()
            
            if entity_rect.collides_with(plat_rect):
                # Determine collision side
                overlap_x = min(entity_rect.x + entity_rect.width - plat_rect.x,
                              plat_rect.x + plat_rect.width - entity_rect.x)
                overlap_y = min(entity_rect.y + entity_rect.height - plat_rect.y,
                              plat_rect.y + plat_rect.height - entity_rect.y)
                
                if overlap_x < overlap_y:
                    # Horizontal collision
                    if entity.vel.x > 0:
                        entity.pos.x = plat_rect.x - entity.width
                        entity.wall_direction = -1
                    else:
                        entity.pos.x = plat_rect.x + plat_rect.width
                        entity.wall_direction = 1
                    entity.vel.x = 0
                    entity.on_wall = True
                else:
                    # Vertical collision
                    if entity.vel.y > 0:
                        entity.pos.y = plat_rect.y - entity.height
                        entity.grounded = True
                    else:
                        entity.pos.y = plat_rect.y + plat_rect.height
                    entity.vel.y = 0


# ============================================================================
# COMBAT SYSTEM
# ============================================================================

class CombatSystem:
    """Handles damage and combat logic"""
    
    @staticmethod
    def calculate_damage(player, weapon, is_crit=False):
        """Calculate damage"""
        damage = weapon.damage * player.damage_mult
        if is_crit:
            damage *= weapon.crit_mult
        return damage
    
    @staticmethod
    def check_crit(weapon, crit_bonus=0):
        """Roll for crit"""
        return random.random() < (weapon.crit_chance + crit_bonus)
    
    @staticmethod
    def player_attack(player, enemies, particle_system):
        """Check player attack hits"""
        if player.attack_timer <= 0:
            return False, None
        
        # Create attack hitbox
        center = player.get_center()
        weapon = player.weapon
        
        # Apply range multiplier
        effective_range = weapon.range * (1 + player.weapon_range_mult)
        
        attack_x = center.x + math.cos(player.attack_angle) * effective_range / 2
        attack_y = center.y + math.sin(player.attack_angle) * effective_range / 2
        
        attack_rect = Rect(
            attack_x - effective_range / 2,
            attack_y - 25,
            effective_range,
            50
        )
        
        # Check enemies
        for enemy in enemies:
            if not enemy.alive:
                continue
            
            if attack_rect.collides_with(enemy.get_rect()):
                # Calculate damage
                is_crit = CombatSystem.check_crit(weapon, player.crit_bonus)
                damage = CombatSystem.calculate_damage(player, weapon, is_crit)
                
                # Apply armor reduction
                damage *= (1 - player.armor)
                
                # Knockback with multiplier
                direction = 1 if enemy.pos.x > player.pos.x else -1
                knockback_force = weapon.knockback * (1 + player.knockback_mult)
                knockback = Vec2(direction * knockback_force, -2)
                
                hit = enemy.take_damage(damage, knockback)
                
                if hit:
                    # Lifesteal
                    if weapon.lifesteal > 0 or player.lifesteal > 0:
                        heal = damage * (weapon.lifesteal + player.lifesteal)
                        player.health = min(player.max_health, player.health + heal)
                    
                    # Particles
                    enemy_center = enemy.get_center()
                    color = (255, 255, 0) if is_crit else (255, 100, 100)
                    particle_system.emit(enemy_center.x, enemy_center.y, color, 15, 4)
                
                return True, enemy
        
        return False, None


# ============================================================================
# CAMERA SYSTEM
# ============================================================================

class Camera:
    """Smooth camera following"""
    
    def __init__(self):
        self.offset = Vec2(0, 0)
        self.target_offset = Vec2(0, 0)
        self.shake_timer = 0
        self.shake_offset = Vec2(0, 0)
    
    def follow(self, target, screen_width, screen_height):
        """Follow target"""
        center = target.get_center()
        self.target_offset.x = center.x - screen_width / 2
        self.target_offset.y = center.y - screen_height / 2
        
        # Add lookahead
        if hasattr(target, 'facing_right'):
            lookahead = Config.CAMERA_LOOKAHEAD if target.facing_right else -Config.CAMERA_LOOKAHEAD
            self.target_offset.x += lookahead
        
        # Smooth lerp
        self.offset.x += (self.target_offset.x - self.offset.x) * Config.CAMERA_SMOOTHNESS
        self.offset.y += (self.target_offset.y - self.offset.y) * Config.CAMERA_SMOOTHNESS
    
    def shake(self):
        """Trigger screen shake"""
        self.shake_timer = Config.SCREEN_SHAKE_DURATION
    
    def update(self, dt):
        """Update effects"""
        if self.shake_timer > 0:
            self.shake_timer -= dt
            intensity = Config.SCREEN_SHAKE_INTENSITY
            self.shake_offset.x = random.uniform(-1, 1) * intensity
            self.shake_offset.y = random.uniform(-1, 1) * intensity
        else:
            self.shake_offset = Vec2(0, 0)
    
    def get_offset(self):
        """Get final offset with shake"""
        return Vec2(
            self.offset.x + self.shake_offset.x,
            self.offset.y + self.shake_offset.y
        )


# ============================================================================
# GAME STATE & UI
# ============================================================================

class GameState(Enum):
    MENU = auto()
    PLAYING = auto()
    UPGRADE_SELECTION = auto()
    PAUSED = auto()
    GAME_OVER = auto()


class UI:
    """Handles all UI rendering"""
    
    def __init__(self, screen):
        self.screen = screen
        self.font = pygame.font.Font(None, 32)
        self.small_font = pygame.font.Font(None, 24)
        self.large_font = pygame.font.Font(None, 48)
    
    def draw_hud(self, player):
        """Draw HUD"""
        padding = 20
        
        # Health bar
        bar_width = 300
        bar_height = 25
        health_pct = player.health / max(1, player.max_health)  # Prevent division by zero
        
        pygame.draw.rect(self.screen, (40, 40, 40), (padding, padding, bar_width, bar_height))
        pygame.draw.rect(self.screen, Config.HEALTH_COLOR, 
                        (padding, padding, int(bar_width * health_pct), bar_height))
        pygame.draw.rect(self.screen, Config.UI_COLOR, (padding, padding, bar_width, bar_height), 2)
        
        health_text = self.small_font.render(f"{int(player.health)} / {player.max_health}", True, Config.UI_COLOR)
        self.screen.blit(health_text, (padding + bar_width / 2 - health_text.get_width() / 2, padding + 3))
        
        # XP bar
        xp_y = padding + bar_height + 10
        xp_pct = player.xp / player.xp_to_next
        
        pygame.draw.rect(self.screen, (40, 40, 40), (padding, xp_y, bar_width, 15))
        pygame.draw.rect(self.screen, Config.XP_COLOR, 
                        (padding, xp_y, int(bar_width * xp_pct), 15))
        pygame.draw.rect(self.screen, Config.UI_COLOR, (padding, xp_y, bar_width, 15), 2)
        
        # Level
        level_text = self.font.render(f"Level {player.level}", True, Config.UI_COLOR)
        self.screen.blit(level_text, (padding, xp_y + 25))
        
        # Weapon info
        weapon_y = xp_y + 65
        weapon_text = self.small_font.render(f"{player.weapon.name}", True, player.weapon.color)
        self.screen.blit(weapon_text, (padding, weapon_y))
        
        dmg_text = self.small_font.render(
            f"DMG: {int(player.weapon.damage * player.damage_mult)}", 
            True, Config.UI_COLOR
        )
        self.screen.blit(dmg_text, (padding, weapon_y + 25))
        
        # Dash charges
        dash_x = padding
        dash_y = weapon_y + 60
        dash_label = self.small_font.render("Dash:", True, Config.UI_COLOR)
        self.screen.blit(dash_label, (dash_x, dash_y))
        
        for i in range(int(player.max_dashes)):
            color = Config.PLAYER_COLOR if i < player.dash_charges else (50, 50, 50)
            pygame.draw.circle(self.screen, color, (dash_x + 60 + i * 30, dash_y + 10), 10)
        
        # Dash cooldown indicator
        if player.dash_cooldown_timer > 0:
            cooldown_pct = player.dash_cooldown_timer / Config.PLAYER_DASH_COOLDOWN
            pygame.draw.arc(self.screen, (255, 255, 255), 
                          (dash_x + 50, dash_y, 25, 25),
                          0, math.pi * 2 * cooldown_pct, 3)
    
    def draw_room_info(self, rooms_cleared, enemy_count):
        """Draw room and enemy count in top-right corner"""
        padding = 20
        x = Config.SCREEN_WIDTH - padding
        
        # Room number
        room_text = self.font.render(f"Room {rooms_cleared + 1}", True, Config.UI_COLOR)
        room_rect = room_text.get_rect(topright=(x, padding))
        self.screen.blit(room_text, room_rect)
        
        # Enemy count
        enemy_text = self.small_font.render(f"Enemies: {enemy_count}", True, Config.UI_COLOR)
        enemy_rect = enemy_text.get_rect(topright=(x, padding + 35))
        self.screen.blit(enemy_text, enemy_rect)
    
    def draw_upgrade_selection(self, upgrades):
        """Draw upgrade selection screen"""
        # Darken background
        overlay = pygame.Surface((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        overlay.set_alpha(200)
        overlay.fill((0, 0, 0))
        self.screen.blit(overlay, (0, 0))
        
        # Title
        title = self.large_font.render("LEVEL UP! Choose an Upgrade:", True, Config.UI_COLOR)
        title_rect = title.get_rect(center=(Config.SCREEN_WIDTH / 2, 100))
        self.screen.blit(title, title_rect)
        
        # Upgrade cards
        card_width = 320
        card_height = 220
        spacing = 60
        start_x = (Config.SCREEN_WIDTH - (card_width * 3 + spacing * 2)) / 2
        
        for i, upgrade in enumerate(upgrades):
            x = start_x + i * (card_width + spacing)
            y = 250
            
            # Card background
            card_rect = pygame.Rect(x, y, card_width, card_height)
            pygame.draw.rect(self.screen, (30, 40, 60), card_rect)
            pygame.draw.rect(self.screen, Config.PLAYER_COLOR, card_rect, 3)
            
            # Upgrade name
            name_text = self.font.render(upgrade.name, True, Config.UI_COLOR)
            name_rect = name_text.get_rect(center=(x + card_width / 2, y + 50))
            self.screen.blit(name_text, name_rect)
            
            # Description
            desc_lines = self._wrap_text(upgrade.description, card_width - 40, self.small_font)
            desc_y = y + 100
            for line in desc_lines:
                line_text = self.small_font.render(line, True, Config.UI_COLOR)
                line_rect = line_text.get_rect(center=(x + card_width / 2, desc_y))
                self.screen.blit(line_text, line_rect)
                desc_y += 30
            
            # Number indicator
            number_text = self.large_font.render(str(i + 1), True, Config.UI_COLOR)
            number_rect = number_text.get_rect(center=(x + card_width / 2, y + card_height - 40))
            self.screen.blit(number_text, number_rect)
    
    def draw_game_over(self, player, rooms_cleared):
        """Draw game over screen"""
        overlay = pygame.Surface((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        overlay.set_alpha(220)
        overlay.fill((0, 0, 0))
        self.screen.blit(overlay, (0, 0))
        
        # Title
        title = self.large_font.render("GAME OVER", True, (255, 50, 50))
        title_rect = title.get_rect(center=(Config.SCREEN_WIDTH / 2, 200))
        self.screen.blit(title, title_rect)
        
        # Stats
        stats = [
            f"Level Reached: {player.level}",
            f"Rooms Cleared: {rooms_cleared}",
            f"Final Weapon: {player.weapon.name}",
            "",
            "Press R to Restart",
            "Press Q to Quit"
        ]
        
        y = 320
        for stat in stats:
            text = self.font.render(stat, True, Config.UI_COLOR)
            text_rect = text.get_rect(center=(Config.SCREEN_WIDTH / 2, y))
            self.screen.blit(text, text_rect)
            y += 50
    
    def draw_pause(self):
        """Draw pause screen"""
        overlay = pygame.Surface((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        overlay.set_alpha(180)
        overlay.fill((0, 0, 0))
        self.screen.blit(overlay, (0, 0))
        
        title = self.large_font.render("PAUSED", True, Config.UI_COLOR)
        title_rect = title.get_rect(center=(Config.SCREEN_WIDTH / 2, Config.SCREEN_HEIGHT / 2))
        self.screen.blit(title, title_rect)
        
        instruction = self.font.render("Press ESC to Resume", True, Config.UI_COLOR)
        instruction_rect = instruction.get_rect(center=(Config.SCREEN_WIDTH / 2, Config.SCREEN_HEIGHT / 2 + 60))
        self.screen.blit(instruction, instruction_rect)
    
    def _wrap_text(self, text, max_width, font):
        """Wrap text to fit within width"""
        words = text.split(' ')
        lines = []
        current_line = []
        
        for word in words:
            test_line = ' '.join(current_line + [word])
            if font.size(test_line)[0] <= max_width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                current_line = [word]
        
        if current_line:
            lines.append(' '.join(current_line))
        
        return lines


# ============================================================================
# MAIN GAME CLASS
# ============================================================================

class Game:
    """Main game controller"""
    
    def __init__(self):
        self.screen = pygame.display.set_mode((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        pygame.display.set_caption(Config.TITLE)
        self.clock = pygame.time.Clock()
        
        # Game state
        self.state = GameState.PLAYING
        self.difficulty = 1
        self.rooms_cleared = 0
        
        # Systems
        self.camera = Camera()
        self.physics = PhysicsEngine()
        self.combat = CombatSystem()
        self.particle_system = ParticleSystem()
        self.ui = UI(self.screen)
        
        # Game objects
        self.player = None
        self.platforms = []
        self.enemies = []
        self.upgrade_choices = []
        
        # Input
        self.mouse_pressed = False
        self.keys_pressed = set()
        
        self._start_game()
    
    def _start_game(self):
        """Initialize new game"""
        self.state = GameState.PLAYING
        self.difficulty = 1
        self.rooms_cleared = 0
        
        # Create player
        self.player = Player(Config.ROOM_WIDTH / 2, 100)
        
        # Generate first room
        self._generate_room()
    
    def _generate_room(self):
        """Generate new room"""
        self.platforms, self.enemies = LevelGenerator.generate_room(self.difficulty)
        
        # Reset player position
        self.player.pos = Vec2(200, 100)
        self.player.vel = Vec2(0, 0)
    
    def _show_upgrade_selection(self):
        """Present upgrade choices"""
        self.state = GameState.UPGRADE_SELECTION
        
        # 30% chance to offer a weapon instead of one regular upgrade
        if random.random() < 0.3:
            regular_upgrades = random.sample(UPGRADE_POOL, 2)
            weapon_upgrade = random.choice(list(WEAPON_UPGRADES.values()))
            self.upgrade_choices = regular_upgrades + [weapon_upgrade]
            random.shuffle(self.upgrade_choices)
        else:
            self.upgrade_choices = random.sample(UPGRADE_POOL, min(3, len(UPGRADE_POOL)))
    
    def handle_events(self):
        """Handle input events"""
        self.mouse_pressed = False
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            
            if event.type == pygame.KEYDOWN:
                self.keys_pressed.add(event.key)
                
                # Pause
                if event.key == pygame.K_ESCAPE:
                    if self.state == GameState.PLAYING:
                        self.state = GameState.PAUSED
                    elif self.state == GameState.PAUSED:
                        self.state = GameState.PLAYING
                
                # Restart
                if event.key == pygame.K_r and self.state == GameState.GAME_OVER:
                    self._start_game()
                
                # Quit
                if event.key == pygame.K_q:
                    return False
                
                # Upgrade selection
                if self.state == GameState.UPGRADE_SELECTION:
                    if event.key == pygame.K_1 and len(self.upgrade_choices) > 0:
                        self._select_upgrade(0)
                    elif event.key == pygame.K_2 and len(self.upgrade_choices) > 1:
                        self._select_upgrade(1)
                    elif event.key == pygame.K_3 and len(self.upgrade_choices) > 2:
                        self._select_upgrade(2)
            
            if event.type == pygame.KEYUP:
                self.keys_pressed.discard(event.key)
            
            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:  # Left click
                    self.mouse_pressed = True
        
        return True
    
    def _select_upgrade(self, index):
        """Apply selected upgrade"""
        upgrade = self.upgrade_choices[index]
        self.player.apply_upgrade(upgrade)
        self.state = GameState.PLAYING
    
    def update(self, dt):
        """Update game logic"""
        if self.state != GameState.PLAYING:
            return
        
        # Get key states
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        
        # Adjust mouse pos for camera
        camera_offset = self.camera.get_offset()
        world_mouse = (mouse_pos[0] + camera_offset.x, mouse_pos[1] + camera_offset.y)
        
        # Update player
        self.player.handle_input(keys, world_mouse, self.mouse_pressed)
        self.player.update(dt)
        self.physics.apply_gravity(self.player, dt)
        self.physics.apply_friction(self.player)
        self.physics.resolve_collisions(self.player, self.platforms)
        
        # Update enemies
        for enemy in self.enemies[:]:
            if not enemy.alive:
                # Grant XP
                if self.player.gain_xp(enemy.stats.xp_value):
                    self.player.level_up()
                    self._show_upgrade_selection()
                
                # Death particles
                enemy_center = enemy.get_center()
                self.particle_system.emit(enemy_center.x, enemy_center.y, enemy.color, 20, 5)
                
                self.enemies.remove(enemy)
                continue
            
            # Check if enemy fell off the map
            if enemy.pos.y > Config.KILL_PLANE_Y:
                enemy.alive = False
                # Grant XP for environmental kill
                if self.player.gain_xp(enemy.stats.xp_value):
                    self.player.level_up()
                    self._show_upgrade_selection()
                self.enemies.remove(enemy)
                continue
            
            enemy.update_ai(self.player, dt)
            enemy.update(dt)
            self.physics.apply_gravity(enemy, dt)
            self.physics.apply_friction(enemy)
            self.physics.resolve_collisions(enemy, self.platforms)
            
            # Enemy attack player
            attack_hitbox = enemy.get_attack_hitbox()
            if attack_hitbox and attack_hitbox.collides_with(self.player.get_rect()):
                direction = 1 if self.player.pos.x > enemy.pos.x else -1
                knockback = Vec2(direction * 8, -4)
                if self.player.take_damage(enemy.stats.damage, knockback):
                    self.camera.shake()
                    
                    # Check death
                    if not self.player.alive:
                        self.state = GameState.GAME_OVER
        
        # Player attacks
        hit, enemy = self.combat.player_attack(self.player, self.enemies, self.particle_system)
        if hit:
            self.camera.shake()
        
        # Check room clear
        if len(self.enemies) == 0 and self.rooms_cleared < 100:  # Cap at 100 rooms
            self.rooms_cleared += 1
            self.difficulty = 1 + self.rooms_cleared // 3
            self._generate_room()
        
        # Update camera
        self.camera.follow(self.player, Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT)
        self.camera.update(dt)
        
        # Update particles
        self.particle_system.update(dt)
    
    def draw(self):
        """Render everything"""
        self.screen.fill(Config.BG_COLOR)
        
        camera_offset = self.camera.get_offset()
        
        # Draw platforms
        for platform in self.platforms:
            platform.draw(self.screen, camera_offset)
        
        # Draw enemies
        for enemy in self.enemies:
            enemy.draw(self.screen, camera_offset)
        
        # Draw player
        self.player.draw(self.screen, camera_offset)
        
        # Draw particles
        self.particle_system.draw(self.screen, camera_offset)
        
        # Draw UI
        self.ui.draw_hud(self.player)
        self.ui.draw_room_info(self.rooms_cleared, len(self.enemies))
        
        # Draw overlays
        if self.state == GameState.UPGRADE_SELECTION:
            self.ui.draw_upgrade_selection(self.upgrade_choices)
        elif self.state == GameState.PAUSED:
            self.ui.draw_pause()
        elif self.state == GameState.GAME_OVER:
            self.ui.draw_game_over(self.player, self.rooms_cleared)
        
        pygame.display.flip()
    
    def run(self):
        """Main game loop"""
        running = True
        
        while running:
            dt = self.clock.tick(Config.FPS) / 1000.0
            
            running = self.handle_events()
            self.update(dt)
            self.draw()
        
        pygame.quit()
        sys.exit()


# ============================================================================
# ENTRY POINT
# ============================================================================

if __name__ == '__main__':
    game = Game()
    game.run()
#!/usr/bin/env python3
"""
ADVANCED 2D SIDE-SCROLLING ROGUELIKE
=====================================
A production-quality action roguelike with deep parkour mechanics, weapon variety,
procedural generation, and RPG progression.

CONTROLS:
    Movement: A/D or Arrow Keys
    Jump: W/Space (hold for higher jump)
    Wall Slide: Hold toward wall while airborne
    Dash: Shift (ground + air, has cooldown)
    Attack: Left Mouse Click
    Pause: ESC
    Restart: R (when dead)

FEATURES:
    - Advanced parkour (wall jump, wall slide, dash, ledge grab, momentum)
    - 6 unique weapon types with special traits
    - Smart enemy AI with telegraphed attacks
    - XP system with upgrade selection on level-up
    - Procedural level generation
    - Physics-based combat with knockback and hitstun
    - Screen shake and game feel polish

ARCHITECTURE:
    - Entity-Component-System inspired design
    - Modular systems (Physics, Combat, AI, Camera, Level Gen)
    - Data-driven weapons and upgrades
    - Clean separation of concerns
"""

import pygame
import math
import random
import sys
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict
from enum import Enum, auto

# Initialize Pygame
pygame.init()

# ============================================================================
# CONFIGURATION & CONSTANTS
# ============================================================================

class Config:
    """Centralized game configuration for easy tuning"""
    
    # Display
    SCREEN_WIDTH = 1280
    SCREEN_HEIGHT = 720
    FPS = 60
    TITLE = "Advanced Roguelike"
    
    # Physics
    GRAVITY = 0.6
    MAX_FALL_SPEED = 15
    GROUND_FRICTION = 0.82
    AIR_FRICTION = 0.96
    
    # Player Movement
    PLAYER_SPEED = 6.5
    PLAYER_ACCEL = 1.2
    PLAYER_JUMP_POWER = 13
    PLAYER_JUMP_MIN = 4
    PLAYER_WALL_JUMP_X = 10
    PLAYER_WALL_JUMP_Y = 12
    PLAYER_WALL_SLIDE_SPEED = 2
    PLAYER_DASH_SPEED = 20
    PLAYER_DASH_DURATION = 0.2
    PLAYER_DASH_COOLDOWN = 0.6
    PLAYER_SIZE = (32, 48)
    LEDGE_GRAB_RANGE = 15
    
    # Combat
    HIT_STUN_DURATION = 0.25
    IFRAME_DURATION = 0.6
    KNOCKBACK_DECAY = 0.88
    SCREEN_SHAKE_INTENSITY = 6
    SCREEN_SHAKE_DURATION = 0.12
    
    # Progression
    PLAYER_BASE_HEALTH = 100
    XP_TO_LEVEL_BASE = 40
    XP_LEVEL_SCALING = 1.4
    
    # Level Generation
    ROOM_WIDTH = 2000
    ROOM_HEIGHT = 1000
    PLATFORM_MIN_WIDTH = 120
    PLATFORM_MAX_WIDTH = 320
    PLATFORM_HEIGHT = 20
    NUM_PLATFORMS = 14
    KILL_PLANE_Y = 1200  # Entities below this die
    
    # Camera
    CAMERA_SMOOTHNESS = 0.1
    CAMERA_LOOKAHEAD = 50
    
    # Colors
    BG_COLOR = (10, 14, 39)
    PLATFORM_COLOR = (45, 64, 89)
    PLAYER_COLOR = (255, 107, 107)
    ENEMY_COLOR = (78, 205, 196)
    ELITE_COLOR = (255, 230, 109)
    UI_COLOR = (255, 255, 255)
    HEALTH_COLOR = (255, 107, 107)
    XP_COLOR = (78, 205, 196)
    ATTACK_COLOR = (255, 200, 50)
    DASH_TRAIL_COLOR = (255, 255, 255)


# ============================================================================
# UTILITY CLASSES
# ============================================================================

@dataclass
class Vec2:
    """2D Vector for physics"""
    x: float = 0.0
    y: float = 0.0
    
    def __add__(self, other):
        return Vec2(self.x + other.x, self.y + other.y)
    
    def __sub__(self, other):
        return Vec2(self.x - other.x, self.y - other.y)
    
    def __mul__(self, scalar):
        return Vec2(self.x * scalar, self.y * scalar)
    
    def length(self):
        return math.sqrt(self.x**2 + self.y**2)
    
    def normalize(self):
        l = self.length()
        if l > 0:
            return Vec2(self.x / l, self.y / l)
        return Vec2(0, 0)
    
    def distance_to(self, other):
        return math.sqrt((self.x - other.x)**2 + (self.y - other.y)**2)
    
    def tuple(self):
        return (int(self.x), int(self.y))


class Rect:
    """Simple rectangle for collision"""
    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
    
    def collides_with(self, other):
        return (self.x < other.x + other.width and
                self.x + self.width > other.x and
                self.y < other.y + other.height and
                self.y + self.height > other.y)
    
    def center(self):
        return Vec2(self.x + self.width / 2, self.y + self.height / 2)
    
    def to_pygame_rect(self):
        return pygame.Rect(int(self.x), int(self.y), int(self.width), int(self.height))


# ============================================================================
# WEAPON SYSTEM
# ============================================================================

class WeaponType(Enum):
    SWORD = auto()
    DAGGER = auto()
    GREATSWORD = auto()
    SPEAR = auto()
    HAMMER = auto()
    WHIP = auto()
    AXE = auto()
    SCYTHE = auto()
    KATANA = auto()
    DUAL_BLADES = auto()
    FLAIL = auto()
    LANCE = auto()


@dataclass
class Weapon:
    """Data-driven weapon configuration"""
    name: str
    weapon_type: WeaponType
    damage: float
    attack_speed: float  # attacks per second
    range: float
    knockback: float
    combo_length: int = 3
    
    # Special traits
    crit_chance: float = 0.1
    crit_mult: float = 2.0
    lifesteal: float = 0.0
    armor_break: float = 0.0
    bleed_chance: float = 0.0
    stun_chance: float = 0.0
    
    # Visual
    color: Tuple = (255, 255, 255)
    swing_arc: float = 90  # degrees


# Weapon Database
WEAPONS = {
    WeaponType.SWORD: Weapon(
        "Longsword", WeaponType.SWORD, 20, 2.5, 50, 4,
        combo_length=3, color=(192, 192, 192)
    ),
    WeaponType.DAGGER: Weapon(
        "Shadow Dagger", WeaponType.DAGGER, 12, 4.5, 35, 2,
        combo_length=4, crit_chance=0.3, crit_mult=2.5, color=(139, 69, 19)
    ),
    WeaponType.GREATSWORD: Weapon(
        "Greatsword", WeaponType.GREATSWORD, 45, 1.0, 75, 12,
        combo_length=2, color=(105, 105, 105)
    ),
    WeaponType.SPEAR: Weapon(
        "War Spear", WeaponType.SPEAR, 25, 2.0, 90, 6,
        combo_length=2, color=(139, 115, 85)
    ),
    WeaponType.HAMMER: Weapon(
        "Warhammer", WeaponType.HAMMER, 40, 1.2, 60, 10,
        combo_length=2, stun_chance=0.35, armor_break=0.5, color=(160, 82, 45)
    ),
    WeaponType.WHIP: Weapon(
        "Chain Whip", WeaponType.WHIP, 18, 3.0, 110, 3,
        combo_length=3, bleed_chance=0.25, color=(139, 0, 0)
    ),
    WeaponType.AXE: Weapon(
        "Battle Axe", WeaponType.AXE, 38, 1.5, 65, 9,
        combo_length=2, crit_chance=0.2, armor_break=0.3, color=(184, 134, 11)
    ),
    WeaponType.SCYTHE: Weapon(
        "Death Scythe", WeaponType.SCYTHE, 32, 1.8, 95, 5,
        combo_length=3, crit_chance=0.25, bleed_chance=0.4, color=(75, 0, 130)
    ),
    WeaponType.KATANA: Weapon(
        "Katana", WeaponType.KATANA, 28, 3.5, 55, 3,
        combo_length=4, crit_chance=0.35, crit_mult=2.2, color=(220, 20, 60)
    ),
    WeaponType.DUAL_BLADES: Weapon(
        "Dual Blades", WeaponType.DUAL_BLADES, 15, 5.0, 40, 2,
        combo_length=6, crit_chance=0.2, color=(70, 130, 180)
    ),
    WeaponType.FLAIL: Weapon(
        "Spiked Flail", WeaponType.FLAIL, 35, 1.3, 80, 11,
        combo_length=2, stun_chance=0.25, bleed_chance=0.3, color=(169, 169, 169)
    ),
    WeaponType.LANCE: Weapon(
        "Knight's Lance", WeaponType.LANCE, 42, 1.1, 120, 15,
        combo_length=1, crit_chance=0.15, color=(255, 215, 0)
    ),
}


# ============================================================================
# UPGRADE SYSTEM
# ============================================================================

class UpgradeType(Enum):
    DAMAGE = auto()
    ATTACK_SPEED = auto()
    CRIT = auto()
    LIFESTEAL = auto()
    DASH_CHARGE = auto()
    MOVE_SPEED = auto()
    WALL_POWER = auto()
    FIRE = auto()
    POISON = auto()
    LIGHTNING = auto()
    HEALTH = auto()
    ARMOR = auto()
    KNOCKBACK = auto()
    COMBO = auto()
    JUMP_POWER = auto()
    DOUBLE_JUMP = auto()
    WEAPON_RANGE = auto()
    BERSERKER = auto()
    GLASS_CANNON = auto()
    TANK = auto()


@dataclass
class Upgrade:
    """Individual upgrade definition"""
    upgrade_type: UpgradeType
    name: str
    description: str
    stat_changes: Dict[str, float]


# Upgrade Pool
UPGRADE_POOL = [
    # Damage upgrades
    Upgrade(UpgradeType.DAMAGE, "Power Strike", "+30% Damage", {"damage_mult": 0.3}),
    Upgrade(UpgradeType.DAMAGE, "Brutal Force", "+60% Damage", {"damage_mult": 0.6}),
    Upgrade(UpgradeType.DAMAGE, "Overwhelming Power", "+100% Damage", {"damage_mult": 1.0}),
    
    # Attack speed upgrades
    Upgrade(UpgradeType.ATTACK_SPEED, "Swift Strikes", "+35% Attack Speed", {"attack_speed_mult": 0.35}),
    Upgrade(UpgradeType.ATTACK_SPEED, "Rapid Assault", "+60% Attack Speed", {"attack_speed_mult": 0.6}),
    
    # Critical upgrades
    Upgrade(UpgradeType.CRIT, "Precision", "+20% Crit Chance", {"crit_bonus": 0.2}),
    Upgrade(UpgradeType.CRIT, "Deadly Strikes", "+35% Crit Chance", {"crit_bonus": 0.35}),
    
    # Sustain upgrades
    Upgrade(UpgradeType.LIFESTEAL, "Vampiric", "+15% Lifesteal", {"lifesteal": 0.15}),
    Upgrade(UpgradeType.LIFESTEAL, "Blood Drinker", "+30% Lifesteal", {"lifesteal": 0.3}),
    
    # Mobility upgrades
    Upgrade(UpgradeType.DASH_CHARGE, "Shadow Step", "+1 Dash Charge", {"max_dashes": 1.0}),
    Upgrade(UpgradeType.MOVE_SPEED, "Agility", "+30% Move Speed", {"move_speed_mult": 0.3}),
    Upgrade(UpgradeType.MOVE_SPEED, "Swift Runner", "+60% Move Speed", {"move_speed_mult": 0.6}),
    Upgrade(UpgradeType.WALL_POWER, "Wall Master", "+40% Wall Jump", {"wall_jump_mult": 0.4}),
    Upgrade(UpgradeType.JUMP_POWER, "Spring Legs", "+25% Jump Power", {"jump_power_mult": 0.25}),
    
    # Elemental upgrades
    Upgrade(UpgradeType.FIRE, "Flame Weapon", "Attacks burn (25 DOT)", {"fire_damage": 25.0}),
    Upgrade(UpgradeType.POISON, "Poison Edge", "Attacks poison (18 DOT)", {"poison_damage": 18.0}),
    Upgrade(UpgradeType.LIGHTNING, "Shock Touch", "Attacks electrify (15 DOT)", {"lightning_damage": 15.0}),
    
    # Defense upgrades
    Upgrade(UpgradeType.HEALTH, "Vitality", "+35 Max Health", {"max_health": 35.0}),
    Upgrade(UpgradeType.HEALTH, "Fortitude", "+70 Max Health", {"max_health": 70.0}),
    Upgrade(UpgradeType.ARMOR, "Iron Skin", "+12% Damage Reduction", {"armor": 0.12}),
    Upgrade(UpgradeType.ARMOR, "Steel Body", "+25% Damage Reduction", {"armor": 0.25}),
    
    # Weapon modifiers
    Upgrade(UpgradeType.KNOCKBACK, "Forceful Blows", "+50% Knockback", {"knockback_mult": 0.5}),
    Upgrade(UpgradeType.WEAPON_RANGE, "Extended Reach", "+30% Weapon Range", {"weapon_range_mult": 0.3}),
    
    # High-risk/reward upgrades
    Upgrade(UpgradeType.BERSERKER, "Berserker", "+80% DMG, -20% Health", 
            {"damage_mult": 0.8, "max_health": -20.0}),
    Upgrade(UpgradeType.GLASS_CANNON, "Glass Cannon", "+150% DMG, -40% Health [RISKY!]", 
            {"damage_mult": 1.5, "max_health": -40.0}),
    Upgrade(UpgradeType.TANK, "Tank", "+100 Health, -30% Move Speed", 
            {"max_health": 100.0, "move_speed_mult": -0.3}),
]

# Special weapon upgrades (only offered as weapon swaps)
WEAPON_UPGRADES = {
    weapon_type: Upgrade(
        UpgradeType.COMBO,  # Using COMBO as weapon upgrade type
        f"Find {weapon.name}",
        f"{weapon.name} ({int(weapon.damage)} DMG, {weapon.attack_speed:.1f} APS)",
        {"weapon_type": weapon_type}
    )
    for weapon_type, weapon in WEAPONS.items()
}


# ============================================================================
# PARTICLE SYSTEM
# ============================================================================

class Particle:
    """Simple particle for visual effects"""
    def __init__(self, x, y, vx, vy, color, lifetime):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.color = color
        self.lifetime = lifetime
        self.max_lifetime = lifetime
        self.size = random.randint(2, 5)
    
    def update(self, dt):
        self.x += self.vx
        self.y += self.vy
        self.vy += 0.3  # Gravity
        self.lifetime -= dt
        return self.lifetime > 0
    
    def draw(self, screen, camera_offset):
        if self.lifetime > 0:
            alpha = int(255 * (self.lifetime / self.max_lifetime))
            alpha = max(0, min(255, alpha))  # Clamp to valid range
            size = max(1, int(self.size * (self.lifetime / self.max_lifetime)))
            x = int(self.x - camera_offset.x)
            y = int(self.y - camera_offset.y)
            
            # Create surface with alpha
            surf = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
            color_with_alpha = (self.color[0], self.color[1], self.color[2], alpha)
            pygame.draw.circle(surf, color_with_alpha, (size, size), size)
            screen.blit(surf, (x - size, y - size))


class ParticleSystem:
    """Manages all particles"""
    def __init__(self):
        self.particles = []
    
    def emit(self, x, y, color, count=10, speed=3):
        """Emit particles"""
        for _ in range(count):
            angle = random.uniform(0, math.pi * 2)
            speed_var = random.uniform(0.5, 1.5) * speed
            vx = math.cos(angle) * speed_var
            vy = math.sin(angle) * speed_var
            lifetime = random.uniform(0.3, 0.8)
            self.particles.append(Particle(x, y, vx, vy, color, lifetime))
    
    def update(self, dt):
        self.particles = [p for p in self.particles if p.update(dt)]
    
    def draw(self, screen, camera_offset):
        for particle in self.particles:
            particle.draw(screen, camera_offset)


# ============================================================================
# ENTITY BASE CLASS
# ============================================================================

class Entity:
    """Base class for all game entities"""
    
    def __init__(self, x, y, width, height):
        self.pos = Vec2(x, y)
        self.vel = Vec2(0, 0)
        self.width = width
        self.height = height
        
        # Physics
        self.grounded = False
        self.on_wall = False
        self.wall_direction = 0
        
        # Combat
        self.health = 100
        self.max_health = 100
        self.alive = True
        self.iframe_timer = 0
        self.hit_stun_timer = 0
        self.knockback = Vec2(0, 0)
        
    def get_rect(self):
        return Rect(self.pos.x, self.pos.y, self.width, self.height)
    
    def get_center(self):
        return Vec2(self.pos.x + self.width / 2, self.pos.y + self.height / 2)
    
    def take_damage(self, damage, knockback_vec=None):
        if self.iframe_timer > 0:
            return False
        
        self.health -= damage
        self.iframe_timer = Config.IFRAME_DURATION
        self.hit_stun_timer = Config.HIT_STUN_DURATION
        
        if knockback_vec:
            self.knockback = knockback_vec
        
        if self.health <= 0:
            self.alive = False
            self.health = 0
        
        return True
    
    def update(self, dt):
        # Update timers
        if self.iframe_timer > 0:
            self.iframe_timer -= dt
        if self.hit_stun_timer > 0:
            self.hit_stun_timer -= dt
        
        # Apply knockback
        if self.knockback.length() > 0.1:
            self.vel.x += self.knockback.x
            self.vel.y += self.knockback.y
            self.knockback.x *= Config.KNOCKBACK_DECAY
            self.knockback.y *= Config.KNOCKBACK_DECAY
        else:
            self.knockback = Vec2(0, 0)


# ============================================================================
# PLAYER CLASS
# ============================================================================

class PlayerState(Enum):
    IDLE = auto()
    RUNNING = auto()
    JUMPING = auto()
    FALLING = auto()
    WALL_SLIDING = auto()
    DASHING = auto()
    ATTACKING = auto()
    LEDGE_GRAB = auto()


class Player(Entity):
    """Player with advanced parkour mechanics"""
    
    def __init__(self, x, y):
        super().__init__(x, y, Config.PLAYER_SIZE[0], Config.PLAYER_SIZE[1])
        
        self.max_health = Config.PLAYER_BASE_HEALTH
        self.health = self.max_health
        
        # Movement state
        self.state = PlayerState.IDLE
        self.facing_right = True
        self.can_wall_jump = False
        
        # Jump mechanics
        self.jump_held = False
        self.coyote_time = 0.15
        self.coyote_timer = 0
        
        # Dash
        self.max_dashes = 1
        self.dash_charges = self.max_dashes
        self.dash_timer = 0
        self.dash_cooldown_timer = 0
        self.dash_dir = Vec2(0, 0)
        
        # Ledge grab
        self.ledge_grabbing = False
        
        # Combat
        self.weapon = WEAPONS[WeaponType.SWORD]
        self.attack_timer = 0
        self.combo_index = 0
        self.combo_window = 0
        self.attack_angle = 0
        
        # Progression
        self.level = 1
        self.xp = 0
        self.xp_to_next = Config.XP_TO_LEVEL_BASE
        
        # Stat modifiers (from upgrades)
        self.damage_mult = 1.0
        self.attack_speed_mult = 1.0
        self.move_speed_mult = 1.0
        self.wall_jump_mult = 1.0
        self.jump_power_mult = 1.0
        self.crit_bonus = 0.0
        self.lifesteal = 0.0
        self.armor = 0.0
        self.fire_damage = 0.0
        self.poison_damage = 0.0
        self.lightning_damage = 0.0
        self.knockback_mult = 1.0
        self.weapon_range_mult = 1.0
        
        # Visual effects
        self.dash_trail = []
    
    def handle_input(self, keys, mouse_pos, mouse_pressed):
        """Process player input"""
        
        if self.hit_stun_timer > 0:
            return
        
        # Horizontal movement
        if self.state != PlayerState.DASHING:
            move_x = 0
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                move_x -= 1
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                move_x += 1
            
            if move_x != 0:
                self.facing_right = move_x > 0
                target_speed = Config.PLAYER_SPEED * (1 + self.move_speed_mult)
                self.vel.x += move_x * Config.PLAYER_ACCEL
                self.vel.x = max(-target_speed, min(target_speed, self.vel.x))
        
        # Jump
        jump_pressed = keys[pygame.K_w] or keys[pygame.K_SPACE] or keys[pygame.K_UP]
        
        if jump_pressed and not self.jump_held:
            self.jump_held = True
            
            if self.ledge_grabbing:
                # Climb from ledge
                self.vel.y = -Config.PLAYER_JUMP_POWER * 0.8
                self.pos.y -= 5
                self.ledge_grabbing = False
            elif self.can_wall_jump and self.on_wall:
                # Wall jump
                self.vel.x = self.wall_direction * Config.PLAYER_WALL_JUMP_X * (1 + self.wall_jump_mult)
                self.vel.y = -Config.PLAYER_WALL_JUMP_Y * (1 + self.wall_jump_mult)
                self.on_wall = False
                self.can_wall_jump = False
                self.dash_charges = self.max_dashes
            elif self.grounded or self.coyote_timer > 0:
                # Normal jump
                self.vel.y = -Config.PLAYER_JUMP_POWER * (1 + self.jump_power_mult)
                self.grounded = False
        
        if not jump_pressed:
            if self.jump_held and self.vel.y < -Config.PLAYER_JUMP_MIN:
                # Variable jump height
                self.vel.y = -Config.PLAYER_JUMP_MIN
            self.jump_held = False
        
        # Wall slide
        if self.on_wall and not self.grounded:
            if keys[pygame.K_DOWN] or keys[pygame.K_s]:
                self.vel.y = min(self.vel.y, Config.PLAYER_WALL_SLIDE_SPEED * 2)
            else:
                self.vel.y = min(self.vel.y, Config.PLAYER_WALL_SLIDE_SPEED)
            self.state = PlayerState.WALL_SLIDING
            self.can_wall_jump = True
        
        # Dash
        if keys[pygame.K_LSHIFT] and self.dash_charges > 0 and self.dash_cooldown_timer <= 0:
            if self.state != PlayerState.DASHING:
                self.start_dash()
        
        # Attack
        if mouse_pressed and self.attack_timer <= 0 and self.state != PlayerState.DASHING:
            self.start_attack(mouse_pos)
    
    def start_dash(self):
        """Initiate dash"""
        dash_dir = Vec2(1 if self.facing_right else -1, 0)
        self.dash_dir = dash_dir
        self.dash_timer = Config.PLAYER_DASH_DURATION
        self.dash_cooldown_timer = Config.PLAYER_DASH_COOLDOWN
        self.dash_charges -= 1
        self.state = PlayerState.DASHING
        self.iframe_timer = Config.PLAYER_DASH_DURATION  # I-frames during dash
        self.dash_trail = []
    
    def start_attack(self, mouse_pos):
        """Initiate attack"""
        attack_speed = self.weapon.attack_speed * (1 + self.attack_speed_mult)
        self.attack_timer = 1.0 / attack_speed
        
        # Calculate attack angle toward mouse
        center = self.get_center()
        dx = mouse_pos[0] - center.x
        dy = mouse_pos[1] - center.y
        self.attack_angle = math.atan2(dy, dx)
        
        # Combo management
        if self.combo_window > 0:
            self.combo_index = (self.combo_index + 1) % self.weapon.combo_length
        else:
            self.combo_index = 0
        
        self.combo_window = 0.5
        self.state = PlayerState.ATTACKING
    
    def gain_xp(self, amount):
        """Add XP and check for level up"""
        self.xp += amount
        if self.xp >= self.xp_to_next:
            return True
        return False
    
    def level_up(self):
        """Level up and reset XP"""
        self.level += 1
        self.xp = 0
        self.xp_to_next = int(Config.XP_TO_LEVEL_BASE * (Config.XP_LEVEL_SCALING ** (self.level - 1)))
    
    def apply_upgrade(self, upgrade):
        """Apply upgrade to player stats"""
        for stat, value in upgrade.stat_changes.items():
            if stat == "weapon_type":
                # Change weapon
                self.weapon = WEAPONS[value]
            elif hasattr(self, stat):
                current = getattr(self, stat)
                new_value = current + value
                
                # Prevent max_health from going below 1
                if stat == "max_health":
                    new_value = max(1, new_value)
                
                setattr(self, stat, new_value)
        
        # Ensure current health doesn't exceed new max health
        self.health = min(self.max_health, self.health)
        
        # Heal on level up (but not below 1 health)
        heal_amount = 25
        self.health = min(self.max_health, max(1, self.health + heal_amount))
    
    def update(self, dt):
        """Update player state"""
        super().update(dt)
        
        # Update timers
        if self.attack_timer > 0:
            self.attack_timer -= dt
        if self.combo_window > 0:
            self.combo_window -= dt
        if self.dash_cooldown_timer > 0:
            self.dash_cooldown_timer -= dt
        
        # Coyote time
        if self.grounded:
            self.coyote_timer = self.coyote_time
        elif self.coyote_timer > 0:
            self.coyote_timer -= dt
        
        # Dash
        if self.dash_timer > 0:
            self.dash_timer -= dt
            self.vel = Vec2(self.dash_dir.x * Config.PLAYER_DASH_SPEED, 0)
            # Add to trail
            self.dash_trail.append((self.pos.x, self.pos.y, 0.1))
            if self.dash_timer <= 0:
                self.vel.x *= 0.5
                self.state = PlayerState.FALLING  # Exit dash state immediately
        
        # Update dash trail
        self.dash_trail = [(x, y, t - dt) for x, y, t in self.dash_trail if t > 0]
        
        # Restore dashes on ground
        if self.grounded and self.dash_charges < self.max_dashes:
            self.dash_charges = self.max_dashes
        
        # Update state
        if self.state != PlayerState.DASHING and self.state != PlayerState.ATTACKING:
            if self.ledge_grabbing:
                self.state = PlayerState.LEDGE_GRAB
            elif not self.grounded:
                if self.on_wall:
                    self.state = PlayerState.WALL_SLIDING
                elif self.vel.y < 0:
                    self.state = PlayerState.JUMPING
                else:
                    self.state = PlayerState.FALLING
            elif abs(self.vel.x) > 0.5:
                self.state = PlayerState.RUNNING
            else:
                self.state = PlayerState.IDLE
        elif self.state == PlayerState.ATTACKING and self.attack_timer <= 0:
            # Exit attacking state when attack finishes
            self.state = PlayerState.IDLE
    
    def draw(self, screen, camera_offset):
        """Draw player"""
        x = int(self.pos.x - camera_offset.x)
        y = int(self.pos.y - camera_offset.y)
        
        # Draw dash trail
        for tx, ty, alpha_timer in self.dash_trail:
            trail_x = int(tx - camera_offset.x)
            trail_y = int(ty - camera_offset.y)
            alpha = int(255 * (alpha_timer / 0.1))
            alpha = max(0, min(255, alpha))  # Clamp alpha to valid range
            surf = pygame.Surface((int(self.width), int(self.height)), pygame.SRCALPHA)
            color_with_alpha = (Config.DASH_TRAIL_COLOR[0], Config.DASH_TRAIL_COLOR[1], 
                              Config.DASH_TRAIL_COLOR[2], alpha)
            pygame.draw.rect(surf, color_with_alpha, (0, 0, int(self.width), int(self.height)))
            screen.blit(surf, (trail_x, trail_y))
        
        # Flash when hit
        color = Config.PLAYER_COLOR
        if self.iframe_timer > 0 and int(self.iframe_timer * 20) % 2:
            color = (255, 255, 255)
        
        # Draw player body
        pygame.draw.rect(screen, color, (x, y, self.width, self.height))
        
        # Draw direction indicator
        direction = 1 if self.facing_right else -1
        indicator_points = [
            (x + self.width / 2 + direction * 15, y + self.height / 2),
            (x + self.width / 2 + direction * 25, y + self.height / 2 - 5),
            (x + self.width / 2 + direction * 25, y + self.height / 2 + 5)
        ]
        pygame.draw.polygon(screen, (255, 255, 255), indicator_points)
        
        # Draw attack arc
        if self.attack_timer > 0:
            center_x = x + self.width / 2
            center_y = y + self.height / 2
            
            weapon_range = self.weapon.range * (1 + self.weapon_range_mult)
            end_x = center_x + math.cos(self.attack_angle) * weapon_range
            end_y = center_y + math.sin(self.attack_angle) * weapon_range
            
            pygame.draw.line(screen, self.weapon.color, (center_x, center_y), (end_x, end_y), 5)
            
            # Draw attack arc
            arc_rect = pygame.Rect(center_x - weapon_range, center_y - weapon_range,
                                  weapon_range * 2, weapon_range * 2)
            start_angle = self.attack_angle - math.radians(self.weapon.swing_arc / 2)
            end_angle = self.attack_angle + math.radians(self.weapon.swing_arc / 2)
            
            # Draw arc segments
            segments = 10
            for i in range(segments):
                t = i / segments
                angle = start_angle + (end_angle - start_angle) * t
                px = center_x + math.cos(angle) * weapon_range
                py = center_y + math.sin(angle) * weapon_range
                pygame.draw.circle(screen, Config.ATTACK_COLOR, (int(px), int(py)), 3)


# ============================================================================
# ENEMY SYSTEM
# ============================================================================

class EnemyType(Enum):
    GRUNT = auto()
    RUSHER = auto()
    HEAVY = auto()
    RANGED = auto()
    ELITE = auto()


@dataclass
class EnemyStats:
    """Enemy configuration"""
    name: str
    health: int
    damage: int
    speed: float
    attack_range: float
    attack_cooldown: float
    aggro_range: float
    xp_value: int
    color: Tuple
    size: Tuple = (35, 45)


ENEMY_TYPES = {
    EnemyType.GRUNT: EnemyStats(
        "Grunt", 40, 8, 3, 45, 1.2, 250, 8, Config.ENEMY_COLOR
    ),
    EnemyType.RUSHER: EnemyStats(
        "Rusher", 25, 12, 6, 35, 0.9, 350, 12, (255, 107, 157)
    ),
    EnemyType.HEAVY: EnemyStats(
        "Heavy", 90, 20, 2, 55, 2.2, 200, 20, (196, 69, 105)
    ),
    EnemyType.RANGED: EnemyStats(
        "Archer", 35, 10, 2.5, 180, 1.8, 450, 16, (120, 111, 166)
    ),
    EnemyType.ELITE: EnemyStats(
        "Elite", 150, 25, 4, 60, 1.4, 350, 40, Config.ELITE_COLOR, (40, 55)
    ),
}


class Enemy(Entity):
    """AI-driven enemy"""
    
    def __init__(self, x, y, enemy_type):
        self.stats = ENEMY_TYPES[enemy_type]
        super().__init__(x, y, self.stats.size[0], self.stats.size[1])
        
        self.enemy_type = enemy_type
        self.max_health = self.stats.health
        self.health = self.max_health
        self.color = self.stats.color
        
        # AI
        self.target = None
        self.patrol_dir = random.choice([-1, 1])
        self.attack_timer = 0
        self.aggro_timer = 0
        self.windup_timer = 0
    
    def update_ai(self, player, dt):
        """AI behavior"""
        if self.hit_stun_timer > 0:
            return
        
        dist = self.get_center().distance_to(player.get_center())
        
        # Aggro
        if dist < self.stats.aggro_range:
            self.target = player
            self.aggro_timer = 3.0
        elif self.aggro_timer > 0:
            self.aggro_timer -= dt
            if self.aggro_timer <= 0:
                self.target = None
        
        # Attack timer
        if self.attack_timer > 0:
            self.attack_timer -= dt
        
        # Behavior
        if self.target and self.target.alive:
            self._chase_target(dt)
        else:
            self._patrol(dt)
    
    def _chase_target(self, dt):
        """Chase player"""
        player_center = self.target.get_center()
        self_center = self.get_center()
        
        dx = player_center.x - self_center.x
        dist = abs(dx)
        
        if dist > self.stats.attack_range:
            direction = 1 if dx > 0 else -1
            self.vel.x = direction * self.stats.speed
        else:
            self.vel.x *= 0.5
            
            if self.attack_timer <= 0:
                self.attack_timer = self.stats.attack_cooldown
                self.windup_timer = 0.35  # Telegraph
    
    def _patrol(self, dt):
        """Patrol"""
        self.vel.x = self.patrol_dir * self.stats.speed * 0.5
        
        if random.random() < 0.01:
            self.patrol_dir *= -1
    
    def get_attack_hitbox(self):
        """Get attack hitbox if attacking"""
        if 0 < self.windup_timer <= 0.15:  # Active frames
            center = self.get_center()
            return Rect(
                center.x - self.stats.attack_range / 2,
                center.y - 25,
                self.stats.attack_range,
                50
            )
        return None
    
    def update(self, dt):
        super().update(dt)
        if self.windup_timer > 0:
            self.windup_timer -= dt
    
    def draw(self, screen, camera_offset):
        """Draw enemy"""
        x = int(self.pos.x - camera_offset.x)
        y = int(self.pos.y - camera_offset.y)
        
        # Flash when hit
        color = self.color
        if self.iframe_timer > 0 and int(self.iframe_timer * 20) % 2:
            color = (255, 255, 255)
        
        # Draw enemy body
        pygame.draw.rect(screen, color, (x, y, self.width, self.height))
        
        # Draw health bar
        health_pct = self.health / self.max_health
        bar_width = self.width
        bar_height = 4
        
        pygame.draw.rect(screen, (50, 50, 50), (x, y - 8, bar_width, bar_height))
        pygame.draw.rect(screen, Config.HEALTH_COLOR, 
                        (x, y - 8, int(bar_width * health_pct), bar_height))
        
        # Draw attack telegraph
        if 0 < self.windup_timer < 0.35:
            # Red flash
            pygame.draw.rect(screen, (255, 0, 0), (x - 5, y - 5, self.width + 10, self.height + 10), 3)


# ============================================================================
# ENVIRONMENT
# ============================================================================

class Platform:
    """Static platform"""
    def __init__(self, x, y, width, height=Config.PLATFORM_HEIGHT):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.color = Config.PLATFORM_COLOR
    
    def get_rect(self):
        return Rect(self.x, self.y, self.width, self.height)
    
    def draw(self, screen, camera_offset):
        x = int(self.x - camera_offset.x)
        y = int(self.y - camera_offset.y)
        pygame.draw.rect(screen, self.color, (x, y, self.width, self.height))
        # Add some visual detail
        pygame.draw.line(screen, (60, 80, 110), (x, y), (x + self.width, y), 2)


class LevelGenerator:
    """Procedural level generation"""
    
    @staticmethod
    def generate_room(difficulty):
        """Generate platforms and enemies"""
        platforms = []
        enemies = []
        
        # Floor
        platforms.append(Platform(0, Config.ROOM_HEIGHT - 60, Config.ROOM_WIDTH, 60))
        
        # Generate platforms
        for i in range(Config.NUM_PLATFORMS):
            width = random.randint(Config.PLATFORM_MIN_WIDTH, Config.PLATFORM_MAX_WIDTH)
            x = random.randint(50, Config.ROOM_WIDTH - width - 50)
            y = random.randint(120, Config.ROOM_HEIGHT - 180)
            
            # Check overlap
            overlap = False
            for p in platforms:
                if abs(p.x - x) < width + 80 and abs(p.y - y) < 80:
                    overlap = True
                    break
            
            if not overlap:
                platforms.append(Platform(x, y, width))
        
        # Spawn enemies
        enemy_count = min(3 + difficulty, 7)
        for i in range(enemy_count):
            plat = random.choice(platforms[1:] if len(platforms) > 1 else platforms)
            
            # Select enemy type based on difficulty
            if difficulty < 2:
                enemy_type = random.choice([EnemyType.GRUNT, EnemyType.RUSHER])
            elif difficulty < 5:
                enemy_type = random.choice([EnemyType.GRUNT, EnemyType.RUSHER, 
                                          EnemyType.HEAVY, EnemyType.RANGED])
            else:
                if random.random() < 0.15:
                    enemy_type = EnemyType.ELITE
                else:
                    enemy_type = random.choice(list(EnemyType)[:-1])
            
            x = plat.x + plat.width / 2
            y = plat.y - 50
            enemies.append(Enemy(x, y, enemy_type))
        
        return platforms, enemies


# ============================================================================
# PHYSICS ENGINE
# ============================================================================

class PhysicsEngine:
    """Handles collision and physics"""
    
    @staticmethod
    def apply_gravity(entity, dt):
        """Apply gravity"""
        # Check if entity is dashing (only players can dash)
        is_dashing = hasattr(entity, 'state') and entity.state == PlayerState.DASHING
        
        if not entity.grounded and not is_dashing:
            entity.vel.y += Config.GRAVITY
            entity.vel.y = min(entity.vel.y, Config.MAX_FALL_SPEED)
    
    @staticmethod
    def apply_friction(entity):
        """Apply friction"""
        if entity.grounded:
            entity.vel.x *= Config.GROUND_FRICTION
        else:
            entity.vel.x *= Config.AIR_FRICTION
    
    @staticmethod
    def resolve_collisions(entity, platforms):
        """Resolve collisions with platforms"""
        entity.grounded = False
        entity.on_wall = False
        
        # Move entity
        entity.pos.x += entity.vel.x
        entity.pos.y += entity.vel.y
        
        entity_rect = entity.get_rect()
        
        # Check platforms
        for platform in platforms:
            plat_rect = platform.get_rect()
            
            if entity_rect.collides_with(plat_rect):
                # Determine collision side
                overlap_x = min(entity_rect.x + entity_rect.width - plat_rect.x,
                              plat_rect.x + plat_rect.width - entity_rect.x)
                overlap_y = min(entity_rect.y + entity_rect.height - plat_rect.y,
                              plat_rect.y + plat_rect.height - entity_rect.y)
                
                if overlap_x < overlap_y:
                    # Horizontal collision
                    if entity.vel.x > 0:
                        entity.pos.x = plat_rect.x - entity.width
                        entity.wall_direction = -1
                    else:
                        entity.pos.x = plat_rect.x + plat_rect.width
                        entity.wall_direction = 1
                    entity.vel.x = 0
                    entity.on_wall = True
                else:
                    # Vertical collision
                    if entity.vel.y > 0:
                        entity.pos.y = plat_rect.y - entity.height
                        entity.grounded = True
                    else:
                        entity.pos.y = plat_rect.y + plat_rect.height
                    entity.vel.y = 0


# ============================================================================
# COMBAT SYSTEM
# ============================================================================

class CombatSystem:
    """Handles damage and combat logic"""
    
    @staticmethod
    def calculate_damage(player, weapon, is_crit=False):
        """Calculate damage"""
        damage = weapon.damage * player.damage_mult
        if is_crit:
            damage *= weapon.crit_mult
        return damage
    
    @staticmethod
    def check_crit(weapon, crit_bonus=0):
        """Roll for crit"""
        return random.random() < (weapon.crit_chance + crit_bonus)
    
    @staticmethod
    def player_attack(player, enemies, particle_system):
        """Check player attack hits"""
        if player.attack_timer <= 0:
            return False, None
        
        # Create attack hitbox
        center = player.get_center()
        weapon = player.weapon
        
        # Apply range multiplier
        effective_range = weapon.range * (1 + player.weapon_range_mult)
        
        attack_x = center.x + math.cos(player.attack_angle) * effective_range / 2
        attack_y = center.y + math.sin(player.attack_angle) * effective_range / 2
        
        attack_rect = Rect(
            attack_x - effective_range / 2,
            attack_y - 25,
            effective_range,
            50
        )
        
        # Check enemies
        for enemy in enemies:
            if not enemy.alive:
                continue
            
            if attack_rect.collides_with(enemy.get_rect()):
                # Calculate damage
                is_crit = CombatSystem.check_crit(weapon, player.crit_bonus)
                damage = CombatSystem.calculate_damage(player, weapon, is_crit)
                
                # Apply armor reduction
                damage *= (1 - player.armor)
                
                # Knockback with multiplier
                direction = 1 if enemy.pos.x > player.pos.x else -1
                knockback_force = weapon.knockback * (1 + player.knockback_mult)
                knockback = Vec2(direction * knockback_force, -2)
                
                hit = enemy.take_damage(damage, knockback)
                
                if hit:
                    # Lifesteal
                    if weapon.lifesteal > 0 or player.lifesteal > 0:
                        heal = damage * (weapon.lifesteal + player.lifesteal)
                        player.health = min(player.max_health, player.health + heal)
                    
                    # Particles
                    enemy_center = enemy.get_center()
                    color = (255, 255, 0) if is_crit else (255, 100, 100)
                    particle_system.emit(enemy_center.x, enemy_center.y, color, 15, 4)
                
                return True, enemy
        
        return False, None


# ============================================================================
# CAMERA SYSTEM
# ============================================================================

class Camera:
    """Smooth camera following"""
    
    def __init__(self):
        self.offset = Vec2(0, 0)
        self.target_offset = Vec2(0, 0)
        self.shake_timer = 0
        self.shake_offset = Vec2(0, 0)
    
    def follow(self, target, screen_width, screen_height):
        """Follow target"""
        center = target.get_center()
        self.target_offset.x = center.x - screen_width / 2
        self.target_offset.y = center.y - screen_height / 2
        
        # Add lookahead
        if hasattr(target, 'facing_right'):
            lookahead = Config.CAMERA_LOOKAHEAD if target.facing_right else -Config.CAMERA_LOOKAHEAD
            self.target_offset.x += lookahead
        
        # Smooth lerp
        self.offset.x += (self.target_offset.x - self.offset.x) * Config.CAMERA_SMOOTHNESS
        self.offset.y += (self.target_offset.y - self.offset.y) * Config.CAMERA_SMOOTHNESS
    
    def shake(self):
        """Trigger screen shake"""
        self.shake_timer = Config.SCREEN_SHAKE_DURATION
    
    def update(self, dt):
        """Update effects"""
        if self.shake_timer > 0:
            self.shake_timer -= dt
            intensity = Config.SCREEN_SHAKE_INTENSITY
            self.shake_offset.x = random.uniform(-1, 1) * intensity
            self.shake_offset.y = random.uniform(-1, 1) * intensity
        else:
            self.shake_offset = Vec2(0, 0)
    
    def get_offset(self):
        """Get final offset with shake"""
        return Vec2(
            self.offset.x + self.shake_offset.x,
            self.offset.y + self.shake_offset.y
        )


# ============================================================================
# GAME STATE & UI
# ============================================================================

class GameState(Enum):
    MENU = auto()
    PLAYING = auto()
    UPGRADE_SELECTION = auto()
    PAUSED = auto()
    GAME_OVER = auto()


class UI:
    """Handles all UI rendering"""
    
    def __init__(self, screen):
        self.screen = screen
        self.font = pygame.font.Font(None, 32)
        self.small_font = pygame.font.Font(None, 24)
        self.large_font = pygame.font.Font(None, 48)
    
    def draw_hud(self, player):
        """Draw HUD"""
        padding = 20
        
        # Health bar
        bar_width = 300
        bar_height = 25
        health_pct = player.health / max(1, player.max_health)  # Prevent division by zero
        
        pygame.draw.rect(self.screen, (40, 40, 40), (padding, padding, bar_width, bar_height))
        pygame.draw.rect(self.screen, Config.HEALTH_COLOR, 
                        (padding, padding, int(bar_width * health_pct), bar_height))
        pygame.draw.rect(self.screen, Config.UI_COLOR, (padding, padding, bar_width, bar_height), 2)
        
        health_text = self.small_font.render(f"{int(player.health)} / {player.max_health}", True, Config.UI_COLOR)
        self.screen.blit(health_text, (padding + bar_width / 2 - health_text.get_width() / 2, padding + 3))
        
        # XP bar
        xp_y = padding + bar_height + 10
        xp_pct = player.xp / player.xp_to_next
        
        pygame.draw.rect(self.screen, (40, 40, 40), (padding, xp_y, bar_width, 15))
        pygame.draw.rect(self.screen, Config.XP_COLOR, 
                        (padding, xp_y, int(bar_width * xp_pct), 15))
        pygame.draw.rect(self.screen, Config.UI_COLOR, (padding, xp_y, bar_width, 15), 2)
        
        # Level
        level_text = self.font.render(f"Level {player.level}", True, Config.UI_COLOR)
        self.screen.blit(level_text, (padding, xp_y + 25))
        
        # Weapon info
        weapon_y = xp_y + 65
        weapon_text = self.small_font.render(f"{player.weapon.name}", True, player.weapon.color)
        self.screen.blit(weapon_text, (padding, weapon_y))
        
        dmg_text = self.small_font.render(
            f"DMG: {int(player.weapon.damage * player.damage_mult)}", 
            True, Config.UI_COLOR
        )
        self.screen.blit(dmg_text, (padding, weapon_y + 25))
        
        # Dash charges
        dash_x = padding
        dash_y = weapon_y + 60
        dash_label = self.small_font.render("Dash:", True, Config.UI_COLOR)
        self.screen.blit(dash_label, (dash_x, dash_y))
        
        for i in range(int(player.max_dashes)):
            color = Config.PLAYER_COLOR if i < player.dash_charges else (50, 50, 50)
            pygame.draw.circle(self.screen, color, (dash_x + 60 + i * 30, dash_y + 10), 10)
        
        # Dash cooldown indicator
        if player.dash_cooldown_timer > 0:
            cooldown_pct = player.dash_cooldown_timer / Config.PLAYER_DASH_COOLDOWN
            pygame.draw.arc(self.screen, (255, 255, 255), 
                          (dash_x + 50, dash_y, 25, 25),
                          0, math.pi * 2 * cooldown_pct, 3)
    
    def draw_room_info(self, rooms_cleared, enemy_count):
        """Draw room and enemy count in top-right corner"""
        padding = 20
        x = Config.SCREEN_WIDTH - padding
        
        # Room number
        room_text = self.font.render(f"Room {rooms_cleared + 1}", True, Config.UI_COLOR)
        room_rect = room_text.get_rect(topright=(x, padding))
        self.screen.blit(room_text, room_rect)
        
        # Enemy count
        enemy_text = self.small_font.render(f"Enemies: {enemy_count}", True, Config.UI_COLOR)
        enemy_rect = enemy_text.get_rect(topright=(x, padding + 35))
        self.screen.blit(enemy_text, enemy_rect)
    
    def draw_upgrade_selection(self, upgrades):
        """Draw upgrade selection screen"""
        # Darken background
        overlay = pygame.Surface((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        overlay.set_alpha(200)
        overlay.fill((0, 0, 0))
        self.screen.blit(overlay, (0, 0))
        
        # Title
        title = self.large_font.render("LEVEL UP! Choose an Upgrade:", True, Config.UI_COLOR)
        title_rect = title.get_rect(center=(Config.SCREEN_WIDTH / 2, 100))
        self.screen.blit(title, title_rect)
        
        # Upgrade cards
        card_width = 320
        card_height = 220
        spacing = 60
        start_x = (Config.SCREEN_WIDTH - (card_width * 3 + spacing * 2)) / 2
        
        for i, upgrade in enumerate(upgrades):
            x = start_x + i * (card_width + spacing)
            y = 250
            
            # Card background
            card_rect = pygame.Rect(x, y, card_width, card_height)
            pygame.draw.rect(self.screen, (30, 40, 60), card_rect)
            pygame.draw.rect(self.screen, Config.PLAYER_COLOR, card_rect, 3)
            
            # Upgrade name
            name_text = self.font.render(upgrade.name, True, Config.UI_COLOR)
            name_rect = name_text.get_rect(center=(x + card_width / 2, y + 50))
            self.screen.blit(name_text, name_rect)
            
            # Description
            desc_lines = self._wrap_text(upgrade.description, card_width - 40, self.small_font)
            desc_y = y + 100
            for line in desc_lines:
                line_text = self.small_font.render(line, True, Config.UI_COLOR)
                line_rect = line_text.get_rect(center=(x + card_width / 2, desc_y))
                self.screen.blit(line_text, line_rect)
                desc_y += 30
            
            # Number indicator
            number_text = self.large_font.render(str(i + 1), True, Config.UI_COLOR)
            number_rect = number_text.get_rect(center=(x + card_width / 2, y + card_height - 40))
            self.screen.blit(number_text, number_rect)
    
    def draw_game_over(self, player, rooms_cleared):
        """Draw game over screen"""
        overlay = pygame.Surface((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        overlay.set_alpha(220)
        overlay.fill((0, 0, 0))
        self.screen.blit(overlay, (0, 0))
        
        # Title
        title = self.large_font.render("GAME OVER", True, (255, 50, 50))
        title_rect = title.get_rect(center=(Config.SCREEN_WIDTH / 2, 200))
        self.screen.blit(title, title_rect)
        
        # Stats
        stats = [
            f"Level Reached: {player.level}",
            f"Rooms Cleared: {rooms_cleared}",
            f"Final Weapon: {player.weapon.name}",
            "",
            "Press R to Restart",
            "Press Q to Quit"
        ]
        
        y = 320
        for stat in stats:
            text = self.font.render(stat, True, Config.UI_COLOR)
            text_rect = text.get_rect(center=(Config.SCREEN_WIDTH / 2, y))
            self.screen.blit(text, text_rect)
            y += 50
    
    def draw_pause(self):
        """Draw pause screen"""
        overlay = pygame.Surface((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        overlay.set_alpha(180)
        overlay.fill((0, 0, 0))
        self.screen.blit(overlay, (0, 0))
        
        title = self.large_font.render("PAUSED", True, Config.UI_COLOR)
        title_rect = title.get_rect(center=(Config.SCREEN_WIDTH / 2, Config.SCREEN_HEIGHT / 2))
        self.screen.blit(title, title_rect)
        
        instruction = self.font.render("Press ESC to Resume", True, Config.UI_COLOR)
        instruction_rect = instruction.get_rect(center=(Config.SCREEN_WIDTH / 2, Config.SCREEN_HEIGHT / 2 + 60))
        self.screen.blit(instruction, instruction_rect)
    
    def _wrap_text(self, text, max_width, font):
        """Wrap text to fit within width"""
        words = text.split(' ')
        lines = []
        current_line = []
        
        for word in words:
            test_line = ' '.join(current_line + [word])
            if font.size(test_line)[0] <= max_width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                current_line = [word]
        
        if current_line:
            lines.append(' '.join(current_line))
        
        return lines


# ============================================================================
# MAIN GAME CLASS
# ============================================================================

class Game:
    """Main game controller"""
    
    def __init__(self):
        self.screen = pygame.display.set_mode((Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT))
        pygame.display.set_caption(Config.TITLE)
        self.clock = pygame.time.Clock()
        
        # Game state
        self.state = GameState.PLAYING
        self.difficulty = 1
        self.rooms_cleared = 0
        
        # Systems
        self.camera = Camera()
        self.physics = PhysicsEngine()
        self.combat = CombatSystem()
        self.particle_system = ParticleSystem()
        self.ui = UI(self.screen)
        
        # Game objects
        self.player = None
        self.platforms = []
        self.enemies = []
        self.upgrade_choices = []
        
        # Input
        self.mouse_pressed = False
        self.keys_pressed = set()
        
        self._start_game()
    
    def _start_game(self):
        """Initialize new game"""
        self.state = GameState.PLAYING
        self.difficulty = 1
        self.rooms_cleared = 0
        
        # Create player
        self.player = Player(Config.ROOM_WIDTH / 2, 100)
        
        # Generate first room
        self._generate_room()
    
    def _generate_room(self):
        """Generate new room"""
        self.platforms, self.enemies = LevelGenerator.generate_room(self.difficulty)
        
        # Reset player position
        self.player.pos = Vec2(200, 100)
        self.player.vel = Vec2(0, 0)
    
    def _show_upgrade_selection(self):
        """Present upgrade choices"""
        self.state = GameState.UPGRADE_SELECTION
        
        # 30% chance to offer a weapon instead of one regular upgrade
        if random.random() < 0.3:
            regular_upgrades = random.sample(UPGRADE_POOL, 2)
            weapon_upgrade = random.choice(list(WEAPON_UPGRADES.values()))
            self.upgrade_choices = regular_upgrades + [weapon_upgrade]
            random.shuffle(self.upgrade_choices)
        else:
            self.upgrade_choices = random.sample(UPGRADE_POOL, min(3, len(UPGRADE_POOL)))
    
    def handle_events(self):
        """Handle input events"""
        self.mouse_pressed = False
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            
            if event.type == pygame.KEYDOWN:
                self.keys_pressed.add(event.key)
                
                # Pause
                if event.key == pygame.K_ESCAPE:
                    if self.state == GameState.PLAYING:
                        self.state = GameState.PAUSED
                    elif self.state == GameState.PAUSED:
                        self.state = GameState.PLAYING
                
                # Restart
                if event.key == pygame.K_r and self.state == GameState.GAME_OVER:
                    self._start_game()
                
                # Quit
                if event.key == pygame.K_q:
                    return False
                
                # Upgrade selection
                if self.state == GameState.UPGRADE_SELECTION:
                    if event.key == pygame.K_1 and len(self.upgrade_choices) > 0:
                        self._select_upgrade(0)
                    elif event.key == pygame.K_2 and len(self.upgrade_choices) > 1:
                        self._select_upgrade(1)
                    elif event.key == pygame.K_3 and len(self.upgrade_choices) > 2:
                        self._select_upgrade(2)
            
            if event.type == pygame.KEYUP:
                self.keys_pressed.discard(event.key)
            
            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:  # Left click
                    self.mouse_pressed = True
        
        return True
    
    def _select_upgrade(self, index):
        """Apply selected upgrade"""
        upgrade = self.upgrade_choices[index]
        self.player.apply_upgrade(upgrade)
        self.state = GameState.PLAYING
    
    def update(self, dt):
        """Update game logic"""
        if self.state != GameState.PLAYING:
            return
        
        # Get key states
        keys = pygame.key.get_pressed()
        mouse_pos = pygame.mouse.get_pos()
        
        # Adjust mouse pos for camera
        camera_offset = self.camera.get_offset()
        world_mouse = (mouse_pos[0] + camera_offset.x, mouse_pos[1] + camera_offset.y)
        
        # Update player
        self.player.handle_input(keys, world_mouse, self.mouse_pressed)
        self.player.update(dt)
        self.physics.apply_gravity(self.player, dt)
        self.physics.apply_friction(self.player)
        self.physics.resolve_collisions(self.player, self.platforms)
        
        # Check if player fell off the map
        if self.player.pos.y > Config.KILL_PLANE_Y:
            self.player.alive = False
            self.player.health = 0
            self.state = GameState.GAME_OVER
        
        # Update enemies
        for enemy in self.enemies[:]:
            if not enemy.alive:
                # Grant XP
                if self.player.gain_xp(enemy.stats.xp_value):
                    self.player.level_up()
                    self._show_upgrade_selection()
                
                # Death particles
                enemy_center = enemy.get_center()
                self.particle_system.emit(enemy_center.x, enemy_center.y, enemy.color, 20, 5)
                
                self.enemies.remove(enemy)
                continue
            
            # Check if enemy fell off the map
            if enemy.pos.y > Config.KILL_PLANE_Y:
                enemy.alive = False
                # Grant XP for environmental kill
                if self.player.gain_xp(enemy.stats.xp_value):
                    self.player.level_up()
                    self._show_upgrade_selection()
                self.enemies.remove(enemy)
                continue
            
            enemy.update_ai(self.player, dt)
            enemy.update(dt)
            self.physics.apply_gravity(enemy, dt)
            self.physics.apply_friction(enemy)
            self.physics.resolve_collisions(enemy, self.platforms)
            
            # Enemy attack player
            attack_hitbox = enemy.get_attack_hitbox()
            if attack_hitbox and attack_hitbox.collides_with(self.player.get_rect()):
                direction = 1 if self.player.pos.x > enemy.pos.x else -1
                knockback = Vec2(direction * 8, -4)
                if self.player.take_damage(enemy.stats.damage, knockback):
                    self.camera.shake()
                    
                    # Check death
                    if not self.player.alive:
                        self.state = GameState.GAME_OVER
        
        # Player attacks
        hit, enemy = self.combat.player_attack(self.player, self.enemies, self.particle_system)
        if hit:
            self.camera.shake()
        
        # Check room clear
        if len(self.enemies) == 0 and self.rooms_cleared < 100:  # Cap at 100 rooms
            self.rooms_cleared += 1
            self.difficulty = 1 + self.rooms_cleared // 3
            self._generate_room()
        
        # Update camera
        self.camera.follow(self.player, Config.SCREEN_WIDTH, Config.SCREEN_HEIGHT)
        self.camera.update(dt)
        
        # Update particles
        self.particle_system.update(dt)
    
    def draw(self):
        """Render everything"""
        self.screen.fill(Config.BG_COLOR)
        
        camera_offset = self.camera.get_offset()
        
        # Draw platforms
        for platform in self.platforms:
            platform.draw(self.screen, camera_offset)
        
        # Draw enemies
        for enemy in self.enemies:
            enemy.draw(self.screen, camera_offset)
        
        # Draw player
        self.player.draw(self.screen, camera_offset)
        
        # Draw particles
        self.particle_system.draw(self.screen, camera_offset)
        
        # Draw UI
        self.ui.draw_hud(self.player)
        self.ui.draw_room_info(self.rooms_cleared, len(self.enemies))
        
        # Draw overlays
        if self.state == GameState.UPGRADE_SELECTION:
            self.ui.draw_upgrade_selection(self.upgrade_choices)
        elif self.state == GameState.PAUSED:
            self.ui.draw_pause()
        elif self.state == GameState.GAME_OVER:
            self.ui.draw_game_over(self.player, self.rooms_cleared)
        
        pygame.display.flip()
    
    def run(self):
        """Main game loop"""
        running = True
        
        while running:
            dt = self.clock.tick(Config.FPS) / 1000.0
            
            running = self.handle_events()
            self.update(dt)
            self.draw()
        
        pygame.quit()
        sys.exit()


# ============================================================================
# ENTRY POINT
# ============================================================================

if __name__ == '__main__':
    game = Game()
    game.run()

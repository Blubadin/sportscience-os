"""Idempotent synthetic seed script for SPORTSCIENCE OS (Sprint 0).

WARNING: 100% synthetic demo data for development and testing only.
All dev credentials below are fake placeholders for local/CI environments.

Demo Credentials (Org A — Kasem Sports Science Center):
  - ORG_ADMIN:            admin@kasem-demo.local      / DemoPass!2026
  - SPORTS_DIETITIAN:     dietitian@kasem-demo.local  / DemoPass!2026
  - SC_COACH:             coach@kasem-demo.local      / DemoPass!2026
  - SPORTS_SCIENCE_STAFF: staff@kasem-demo.local      / DemoPass!2026
  - ATHLETE:              athlete1@kasem-demo.local   / DemoPass!2026

Demo Credentials (Org B — Test Isolation Club):
  - ORG_ADMIN:            admin@isolation-demo.local  / DemoPass!2026
"""

import asyncio
import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from passlib.context import CryptContext
from sqlalchemy import select

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.consent import CURRENT_CONSENT_VERSION  # noqa: E402
from app.core.database import AsyncSessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    AthleteAnthropometry,
    AthleteCareAssignment,
    AthleteProfile,
    AthleteStreak,
    DataConsent,
    FoodItem,
    Organization,
    Team,
    User,
)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")


def sid(key: str) -> uuid.UUID:
    return uuid.uuid5(SEED_NS, key)


# 65 realistic Thai & sports nutrition food items (per 100g / 100ml)
# Format: (slug, name_th, name_en, source, category, state, factor, kcal, pro, cho, fat, fiber, sodium, leucine, servings, supp_meta)
THAI_FOOD_ITEMS = [
    ("rice-jasmine-cooked", "ข้าวสวยหอมมะลิ", "Steamed Jasmine Rice", "THAI_FCT", "Grain", "COOKED", "2.80", "130", "2.7", "28.2", "0.3", "0.4", "1", "0.22", [{"unit": "ทัพพี", "grams": 60}, {"unit": "จาน", "grams": 180}], None),
    ("rice-brown-cooked", "ข้าวกล้องหุงสุก", "Steamed Brown Rice", "THAI_FCT", "Grain", "COOKED", "2.50", "112", "2.6", "23.5", "0.9", "1.8", "5", "0.21", [{"unit": "ทัพพี", "grams": 60}, {"unit": "จาน", "grams": 180}], None),
    ("rice-sticky-cooked", "ข้าวเหนียวนึ่ง", "Steamed Sticky Rice", "THAI_FCT", "Grain", "COOKED", "2.20", "169", "3.5", "37.4", "0.3", "1.0", "2", "0.29", [{"unit": "ปั้น", "grams": 60}, {"unit": "กระติบเล็ก", "grams": 120}], None),
    ("rice-jasmine-raw", "ข้าวสารหอมมะลิดิบ", "Raw Jasmine Rice", "THAI_FCT", "Grain", "RAW", "2.80", "358", "7.1", "79.0", "0.7", "1.3", "5", "0.58", [{"unit": "ถ้วยตวง", "grams": 180}], None),
    ("bread-wholewheat", "ขนมปังโฮลวีต", "Whole Wheat Bread", "USDA", "Grain", "READY_TO_EAT", "1.00", "247", "13.0", "41.3", "3.4", "6.8", "400", "0.88", [{"unit": "แผ่น", "grams": 30}], None),
    ("oats-rolled-raw", "ข้าวโอ๊ตแผ่นดิบ", "Rolled Oats", "USDA", "Grain", "RAW", "2.50", "389", "16.9", "66.3", "6.9", "10.6", "2", "1.28", [{"unit": "ช้อนกินข้าว", "grams": 10}, {"unit": "ถ้วย", "grams": 80}], None),
    ("noodle-small-cooked", "เส้นเล็กต้มสุก", "Cooked Small Rice Noodles", "THAI_FCT", "Grain", "COOKED", "2.20", "109", "1.8", "24.0", "0.2", "1.0", "19", "0.14", [{"unit": "ทัพพี", "grams": 60}, {"unit": "ชาม", "grams": 150}], None),
    ("glass-noodle-cooked", "วุ้นเส้นลวก", "Cooked Glass Noodles", "THAI_FCT", "Grain", "COOKED", "3.00", "85", "0.2", "21.0", "0.0", "0.2", "10", "0.01", [{"unit": "ทัพพี", "grams": 60}], None),
    ("sweet-potato-steamed", "มันเทศนึ่ง", "Steamed Sweet Potato", "THAI_FCT", "Carb", "COOKED", "0.95", "90", "2.0", "20.7", "0.1", "3.3", "36", "0.12", [{"unit": "หัวกลาง", "grams": 150}, {"unit": "ชิ้น", "grams": 70}], None),
    ("potato-boiled", "มันฝรั่งต้ม", "Boiled Potato", "USDA", "Carb", "COOKED", "1.00", "87", "1.9", "20.1", "0.1", "1.8", "5", "0.11", [{"unit": "หัวกลาง", "grams": 150}], None),
    ("corn-sweet-boiled", "ข้าวโพดหวานต้ม", "Boiled Sweet Corn", "THAI_FCT", "Carb", "COOKED", "1.00", "96", "3.4", "21.0", "1.5", "2.4", "1", "0.35", [{"unit": "ฝัก", "grams": 140}, {"unit": "ทัพพี", "grams": 60}], None),
    ("taro-steamed", "เผือกนึ่ง", "Steamed Taro", "THAI_FCT", "Carb", "COOKED", "0.95", "142", "0.5", "34.6", "0.1", "5.1", "15", "0.04", [{"unit": "ชิ้น", "grams": 60}], None),
    ("kaprao-chicken-rice", "ข้าวผัดกะเพราอกไก่", "Stir-Fried Basil Chicken Breast with Rice", "INMUCAL", "Thai Dish", "COOKED", "1.00", "168", "10.8", "20.4", "4.8", "0.8", "460", "0.85", [{"unit": "จาน", "grams": 320}, {"unit": "ทัพพีกับข้าว", "grams": 100}], None),
    ("khao-man-gai-lean", "ข้าวมันไก่ไม่หนัง", "Thai Chicken Rice (Skinless)", "INMUCAL", "Thai Dish", "COOKED", "1.00", "162", "9.5", "19.8", "4.9", "0.5", "340", "0.75", [{"unit": "จาน", "grams": 320}], None),
    ("khao-moo-daeng", "ข้าวหมูแดง", "Barbecue Pork with Rice", "INMUCAL", "Thai Dish", "COOKED", "1.00", "178", "8.6", "24.2", "5.0", "0.7", "420", "0.68", [{"unit": "จาน", "grams": 320}], None),
    ("khao-kai-jeow", "ข้าวไข่เจียว", "Thai Omelette with Rice", "INMUCAL", "Thai Dish", "COOKED", "1.00", "212", "6.2", "22.5", "10.8", "0.4", "310", "0.52", [{"unit": "จาน", "grams": 260}], None),
    ("khao-tom-gai", "ข้าวต้มไก่", "Thai Chicken Rice Porridge", "INMUCAL", "Thai Dish", "COOKED", "1.00", "68", "4.8", "9.6", "1.1", "0.3", "240", "0.38", [{"unit": "ชาม", "grams": 350}], None),
    ("suki-nam-gai", "สุกี้น้ำไก่", "Thai Chicken Suki Soup", "INMUCAL", "Thai Dish", "COOKED", "1.00", "78", "7.4", "8.1", "1.7", "1.5", "380", "0.59", [{"unit": "ชาม", "grams": 400}], None),
    ("noodle-small-clear", "ก๋วยเตี๋ยวเส้นเล็กน้ำใส", "Clear Soup Rice Noodle Bowl", "INMUCAL", "Thai Dish", "COOKED", "1.00", "88", "5.2", "12.4", "1.8", "0.8", "410", "0.40", [{"unit": "ชาม", "grams": 380}], None),
    ("pad-see-ew-gai", "ผัดซีอิ๊วไก่", "Stir-Fried Flat Noodles with Chicken", "INMUCAL", "Thai Dish", "COOKED", "1.00", "172", "7.8", "20.1", "6.6", "1.2", "490", "0.61", [{"unit": "จาน", "grams": 330}], None),
    ("rad-na-gai", "ราดหน้าไก่", "Thai Gravy Noodles with Chicken", "INMUCAL", "Thai Dish", "COOKED", "1.00", "102", "5.9", "12.8", "2.9", "1.1", "440", "0.46", [{"unit": "จาน", "grams": 380}], None),
    ("kway-teow-gai-mara", "ก๋วยเตี๋ยวไก่มะระ", "Braised Chicken Noodle Soup", "INMUCAL", "Thai Dish", "COOKED", "1.00", "96", "6.8", "11.2", "2.6", "0.9", "450", "0.54", [{"unit": "ชาม", "grams": 400}], None),
    ("tom-yum-goong-clear", "ต้มยำกุ้งน้ำใส", "Clear Tom Yum Soup with Shrimp", "INMUCAL", "Thai Dish", "COOKED", "1.00", "46", "6.1", "3.2", "0.9", "0.6", "510", "0.49", [{"unit": "ถ้วย", "grams": 250}], None),
    ("tom-jued-tofu-pork", "ต้มจืดเต้าหู้หมูสับ", "Clear Tofu & Minced Pork Soup", "INMUCAL", "Thai Dish", "COOKED", "1.00", "52", "5.4", "2.0", "2.4", "0.5", "320", "0.43", [{"unit": "ถ้วย", "grams": 250}], None),
    ("green-curry-chicken", "แกงเขียวหวานไก่", "Thai Green Curry with Chicken", "INMUCAL", "Thai Dish", "COOKED", "1.00", "134", "7.9", "4.8", "9.2", "1.2", "390", "0.62", [{"unit": "ถ้วย", "grams": 200}], None),
    ("laab-gai", "ลาบไก่", "Spicy Minced Chicken Salad (Laab Gai)", "INMUCAL", "Thai Dish", "COOKED", "1.00", "126", "17.4", "5.6", "3.6", "1.4", "520", "1.39", [{"unit": "จาน", "grams": 150}, {"unit": "ทัพพี", "grams": 60}], None),
    ("som-tum-thai", "ส้มตำไทย", "Thai Green Papaya Salad", "INMUCAL", "Thai Dish", "READY_TO_EAT", "1.00", "62", "2.1", "11.4", "0.9", "1.9", "560", "0.14", [{"unit": "จาน", "grams": 180}], None),
    ("yam-gai-zap", "ข้าวยำไก่แซ่บ", "Spicy Crispy Chicken Rice Bowl", "INMUCAL", "Thai Dish", "COOKED", "1.00", "195", "9.4", "23.8", "6.8", "0.9", "510", "0.73", [{"unit": "จาน", "grams": 300}], None),
    ("chicken-breast-raw", "อกไก่ดิบไม่หนัง", "Raw Skinless Chicken Breast", "THAI_FCT", "Protein", "RAW", "0.75", "110", "23.1", "0.0", "1.2", "0.0", "65", "1.85", [{"unit": "ชิ้น/ฝ่ามือ", "grams": 120}], None),
    ("chicken-breast-steamed", "อกไก่นึ่ง", "Steamed Skinless Chicken Breast", "THAI_FCT", "Protein", "COOKED", "0.75", "151", "31.0", "0.0", "2.6", "0.0", "74", "2.48", [{"unit": "ชิ้น/ฝ่ามือ", "grams": 100}, {"unit": "ช้อนกินข้าว", "grams": 15}], None),
    ("chicken-tenderloin-grilled", "สันในไก่ย่าง", "Grilled Chicken Tenderloin", "THAI_FCT", "Protein", "COOKED", "0.76", "146", "30.2", "0.0", "2.3", "0.0", "70", "2.41", [{"unit": "ชิ้น", "grams": 80}], None),
    ("pork-tenderloin-raw", "สันในหมูดิบ", "Raw Pork Tenderloin", "THAI_FCT", "Protein", "RAW", "0.74", "118", "21.0", "0.0", "3.5", "0.0", "52", "1.68", [{"unit": "ชิ้น/ฝ่ามือ", "grams": 120}], None),
    ("pork-minced-lean-cooked", "หมูสับไม่ติดมันรวนสุก", "Cooked Lean Minced Pork", "THAI_FCT", "Protein", "COOKED", "0.74", "178", "26.4", "0.0", "7.4", "0.0", "68", "2.11", [{"unit": "ช้อนกินข้าว", "grams": 15}, {"unit": "ทัพพี", "grams": 60}], None),
    ("beef-lean-grilled", "เนื้อวัวไม่ติดมันย่าง", "Grilled Lean Beef", "USDA", "Protein", "COOKED", "0.72", "192", "29.5", "0.0", "7.5", "0.0", "62", "2.36", [{"unit": "ชิ้น/ฝ่ามือ", "grams": 100}], None),
    ("tilapia-steamed", "ปลานิลนึ่ง", "Steamed Nile Tilapia", "THAI_FCT", "Protein", "COOKED", "0.80", "128", "26.2", "0.0", "2.7", "0.0", "56", "2.12", [{"unit": "ชิ้น/ฝ่ามือ", "grams": 100}, {"unit": "ตัวกลาง", "grams": 220}], None),
    ("salmon-grilled", "ปลาแซลมอนย่าง", "Grilled Atlantic Salmon", "USDA", "Protein", "COOKED", "0.82", "206", "22.1", "0.0", "12.4", "0.0", "61", "1.79", [{"unit": "ชิ้น/ฝ่ามือ", "grams": 100}], None),
    ("tuna-water-canned", "ปลาทูน่าในน้ำแร่", "Canned Tuna in Spring Water", "USDA", "Protein", "READY_TO_EAT", "1.00", "109", "24.0", "0.0", "0.8", "0.0", "320", "1.95", [{"unit": "กระป๋อง (เนื้อปลา)", "grams": 120}, {"unit": "ช้อนกินข้าว", "grams": 20}], None),
    ("shrimp-boiled", "กุ้งต้มสุก", "Boiled Shrimp", "THAI_FCT", "Protein", "COOKED", "0.75", "99", "24.0", "0.2", "0.3", "0.0", "111", "1.90", [{"unit": "ตัวกลาง", "grams": 15}, {"unit": "ช้อนกินข้าว", "grams": 20}], None),
    ("egg-boiled", "ไข่ต้มสุก", "Hard-Boiled Egg", "THAI_FCT", "Protein", "COOKED", "1.00", "155", "12.6", "1.1", "10.6", "0.0", "124", "1.09", [{"unit": "ฟอง", "grams": 50}], None),
    ("egg-white-boiled", "ไข่ขาวต้ม", "Boiled Egg White", "THAI_FCT", "Protein", "COOKED", "1.00", "52", "10.9", "0.7", "0.2", "0.0", "166", "1.02", [{"unit": "ฟอง (ไข่ขาว)", "grams": 33}], None),
    ("egg-poached", "ไข่ดาวน้ำ", "Poached Egg", "THAI_FCT", "Protein", "COOKED", "1.00", "143", "12.5", "0.7", "9.5", "0.0", "140", "1.08", [{"unit": "ฟอง", "grams": 50}], None),
    ("tofu-firm", "เต้าหู้ขาวแข็ง", "Firm White Tofu", "THAI_FCT", "Protein", "READY_TO_EAT", "1.00", "144", "15.8", "3.9", "8.7", "2.3", "14", "1.20", [{"unit": "ก้อนเล็ก", "grams": 100}, {"unit": "ชิ้น", "grams": 50}], None),
    ("soy-milk-unsweetened", "นมถั่วเหลืองไม่หวาน", "Unsweetened Soy Milk", "THAI_FCT", "Dairy/Alt", "LIQUID", "1.00", "33", "3.3", "1.6", "1.8", "0.6", "34", "0.25", [{"unit": "กล่อง", "grams": 250}, {"unit": "แก้ว", "grams": 200}], None),
    ("greek-yogurt-plain", "กรีกโยเกิร์ตรสธรรมชาติ", "Plain Greek Yogurt", "USDA", "Dairy/Alt", "READY_TO_EAT", "1.00", "73", "10.0", "3.6", "1.9", "0.0", "36", "0.98", [{"unit": "ถ้วย", "grams": 135}, {"unit": "ช้อนกินข้าว", "grams": 20}], None),
    ("milk-low-fat", "นมจืดไขมันต่ำ", "Low-Fat Milk", "THAI_FCT", "Dairy/Alt", "LIQUID", "1.00", "50", "3.4", "5.0", "1.5", "0.0", "44", "0.33", [{"unit": "กล่อง", "grams": 200}, {"unit": "แก้ว", "grams": 250}], None),
    ("banana-cavendish", "กล้วยหอม", "Cavendish Banana", "THAI_FCT", "Fruit", "READY_TO_EAT", "1.00", "89", "1.1", "22.8", "0.3", "2.6", "1", "0.07", [{"unit": "ลูกกลาง", "grams": 118}], None),
    ("apple-red", "แอปเปิ้ลแดง", "Red Apple", "USDA", "Fruit", "READY_TO_EAT", "1.00", "52", "0.3", "13.8", "0.2", "2.4", "1", "0.01", [{"unit": "ลูกกลาง", "grams": 160}], None),
    ("watermelon", "แตงโม", "Watermelon", "THAI_FCT", "Fruit", "READY_TO_EAT", "1.00", "30", "0.6", "7.6", "0.2", "0.4", "1", "0.02", [{"unit": "ชิ้น", "grams": 150}], None),
    ("pineapple", "สับปะรด", "Pineapple", "THAI_FCT", "Fruit", "READY_TO_EAT", "1.00", "50", "0.5", "13.1", "0.1", "1.4", "1", "0.02", [{"unit": "ชิ้น", "grams": 100}], None),
    ("orange-tangerine", "ส้มเขียวหวาน", "Thai Tangerine", "THAI_FCT", "Fruit", "READY_TO_EAT", "1.00", "47", "0.8", "12.0", "0.2", "1.8", "2", "0.02", [{"unit": "ลูกกลาง", "grams": 90}], None),
    ("papaya-ripe", "มะละกอสุก", "Ripe Papaya", "THAI_FCT", "Fruit", "READY_TO_EAT", "1.00", "43", "0.5", "10.8", "0.3", "1.7", "8", "0.02", [{"unit": "ชิ้น", "grams": 120}], None),
    ("dragon-fruit", "แก้วมังกร", "Dragon Fruit", "THAI_FCT", "Fruit", "READY_TO_EAT", "1.00", "60", "1.2", "13.0", "0.0", "3.0", "1", "0.04", [{"unit": "ครึ่งลูก", "grams": 150}], None),
    ("broccoli-steamed", "บล็อกโคลี่นึ่ง", "Steamed Broccoli", "USDA", "Vegetable", "COOKED", "1.00", "35", "2.4", "7.2", "0.4", "3.3", "41", "0.13", [{"unit": "ทัพพี", "grams": 60}], None),
    ("morning-glory-stirfry", "ผักบุ้งไฟแดง", "Stir-Fried Morning Glory", "INMUCAL", "Vegetable", "COOKED", "1.00", "76", "2.3", "4.8", "5.3", "2.1", "340", "0.12", [{"unit": "ทัพพี", "grams": 60}, {"unit": "จาน", "grams": 150}], None),
    ("kale-blanched", "คะน้าลวก", "Blanched Chinese Kale", "THAI_FCT", "Vegetable", "COOKED", "1.00", "28", "2.6", "4.5", "0.4", "2.5", "18", "0.14", [{"unit": "ทัพพี", "grams": 60}], None),
    ("cucumber-fresh", "แตงกวาสด", "Fresh Cucumber", "THAI_FCT", "Vegetable", "READY_TO_EAT", "1.00", "15", "0.7", "3.6", "0.1", "0.5", "2", "0.02", [{"unit": "ลูก", "grams": 70}], None),
    ("avocado-fresh", "อะโวคาโดสด", "Fresh Avocado", "USDA", "Fat", "READY_TO_EAT", "1.00", "160", "2.0", "8.5", "14.7", "6.7", "7", "0.14", [{"unit": "ครึ่งลูก", "grams": 75}], None),
    ("almonds-roasted", "อัลมอนด์อบ", "Dry-Roasted Almonds", "USDA", "Fat", "READY_TO_EAT", "1.00", "598", "21.0", "21.0", "52.5", "10.9", "1", "1.47", [{"unit": "กำมือ", "grams": 28}, {"unit": "ช้อนกินข้าว", "grams": 10}], None),
    ("peanut-butter-natural", "เนยถั่วธรรมชาติ", "Natural Peanut Butter", "USDA", "Fat", "READY_TO_EAT", "1.00", "588", "25.1", "20.0", "50.4", "6.0", "17", "1.67", [{"unit": "ช้อนกินข้าว", "grams": 16}], None),
    ("olive-oil", "น้ำมันมะกอก", "Extra Virgin Olive Oil", "USDA", "Fat", "LIQUID", "1.00", "884", "0.0", "0.0", "100.0", "0.0", "2", "0.00", [{"unit": "ช้อนกินข้าว", "grams": 14}, {"unit": "ช้อนชา", "grams": 5}], None),
    ("chia-seeds", "เมล็ดเจีย", "Chia Seeds", "USDA", "Fat", "READY_TO_EAT", "1.00", "486", "16.5", "42.1", "30.7", "34.4", "16", "1.37", [{"unit": "ช้อนกินข้าว", "grams": 12}], None),
    ("supp-whey-isolate", "เวย์โปรตีนไอโซเลต (Whey Protein Isolate)", "Whey Protein Isolate", "SUPPLEMENT", "Supplement", "READY_TO_EAT", "1.00", "370", "85.0", "3.3", "1.0", "0.0", "250", "9.60", [{"unit": "สกู๊ป", "grams": 30}], {"brand": "DemoSport Nutrition", "certification": "INFORMED_SPORT", "batch_no": "IS-2026-WP01"}),
    ("supp-electrolyte-drink", "เครื่องดื่มเกลือแร่ (Electrolyte Drink)", "Isotonic Electrolyte Drink", "SUPPLEMENT", "Supplement", "LIQUID", "1.00", "26", "0.0", "6.5", "0.0", "0.0", "80", "0.00", [{"unit": "ขวด", "grams": 500}, {"unit": "แก้ว", "grams": 250}], {"brand": "DemoSport Hydration", "certification": "INFORMED_SPORT", "batch_no": "IS-2026-EL04"}),
    ("supp-cho-energy-gel", "เจลให้พลังงาน (Carbohydrate Energy Gel)", "Carbohydrate Energy Gel", "SUPPLEMENT", "Supplement", "READY_TO_EAT", "1.00", "250", "0.0", "62.5", "0.0", "0.0", "180", "0.00", [{"unit": "ซอง", "grams": 40}], {"brand": "DemoSport Endurance", "certification": "NSF_CERTIFIED", "batch_no": "NSF-2026-CG09"}),
    ("supp-creatine-mono", "ครีเอทีนโมโนไฮเดรต (Creatine Monohydrate)", "Creatine Monohydrate", "SUPPLEMENT", "Supplement", "READY_TO_EAT", "1.00", "0", "0.0", "0.0", "0.0", "0.0", "0", "0.00", [{"unit": "สกู๊ป", "grams": 5}], {"brand": "DemoSport Power", "certification": "INFORMED_SPORT", "batch_no": "IS-2026-CR02"}),
]


async def upsert(session, model, obj_id: uuid.UUID, values: dict) -> None:
    existing = await session.get(model, obj_id)
    if existing is None:
        session.add(model(id=obj_id, **values))
    else:
        for key, value in values.items():
            setattr(existing, key, value)


async def seed() -> None:
    dev_pw_hash = pwd_context.hash("DemoPass!2026")
    today = date.today()

    async with AsyncSessionLocal() as session:
        # 1. Organizations (Org A & Org B for multi-tenant isolation tests)
        org_a_id = sid("org-a")
        org_b_id = sid("org-b")
        await upsert(
            session,
            Organization,
            org_a_id,
            {
                "name": "Kasem Sports Science Center",
                "type": "UNIVERSITY",
                "timezone": "Asia/Bangkok",
                "settings": {"synthetic_demo": True},
            },
        )
        await upsert(
            session,
            Organization,
            org_b_id,
            {
                "name": "Test Isolation Club",
                "type": "CLUB",
                "timezone": "Asia/Bangkok",
                "settings": {"synthetic_demo": True},
            },
        )

        # 2. Teams in Org A
        team_badminton_id = sid("team-badminton")
        team_volleyball_id = sid("team-volleyball")
        await upsert(
            session,
            Team,
            team_badminton_id,
            {
                "organization_id": org_a_id,
                "name": "Badminton National Dev",
                "sport_type": "BADMINTON",
                "season_phase": "IN_SEASON",
            },
        )
        await upsert(
            session,
            Team,
            team_volleyball_id,
            {
                "organization_id": org_a_id,
                "name": "Indoor Volleyball",
                "sport_type": "VOLLEYBALL",
                "season_phase": "PRE_SEASON",
            },
        )

        # 3. Users (5 roles in Org A + 1 Admin in Org B)
        users_spec = [
            ("user-admin-a", org_a_id, "admin@kasem-demo.local", "สมชาย บริหาร (Demo Admin)", "ORG_ADMIN"),
            ("user-dietitian-a", org_a_id, "dietitian@kasem-demo.local", "ดร.พิมพ์ใจ โภชนา (Demo Dietitian)", "SPORTS_DIETITIAN"),
            ("user-coach-a", org_a_id, "coach@kasem-demo.local", "โค้ชวิทยา สมรรถภาพ (Demo Coach)", "SC_COACH"),
            ("user-staff-a", org_a_id, "staff@kasem-demo.local", "นภัสสร นักวิทย์ (Demo Staff)", "SPORTS_SCIENCE_STAFF"),
            ("user-athlete-1", org_a_id, "athlete1@kasem-demo.local", "ณัฐพงศ์ แบดมินตัน (Demo Athlete)", "ATHLETE"),
            ("user-admin-b", org_b_id, "admin@isolation-demo.local", "Isolation Admin (Org B)", "ORG_ADMIN"),
        ]
        for key, org_id, email, full_name, role in users_spec:
            await upsert(
                session,
                User,
                sid(key),
                {
                    "organization_id": org_id,
                    "email": email,
                    "password_hash": dev_pw_hash,
                    "full_name": full_name,
                    "role": role,
                    "is_active": True,
                },
            )

        await session.flush()

        # 4. 5 Athlete Profiles with Anthropometry, Care Assignments, Consents & Streaks
        athletes_spec = [
            ("ath-001", "ATH-2026-001", sid("user-athlete-1"), team_badminton_id, "Singles", date(2004, 5, 12), "MALE", "ACTIVE", "FULL_MACROS", True, Decimal("176.5"), Decimal("69.4"), Decimal("11.2"), Decimal("61.6")),
            ("ath-002", "ATH-2026-002", None, team_badminton_id, "Doubles", date(2005, 8, 22), "FEMALE", "ATTENTION", "PORTION_BLOCKS", True, Decimal("164.0"), Decimal("57.2"), Decimal("18.4"), Decimal("46.7")),
            ("ath-003", "ATH-2026-003", None, team_badminton_id, "Singles", date(2003, 11, 3), "FEMALE", "ACTIVE", "ADHERENCE_ONLY", False, Decimal("166.0"), Decimal("58.0"), Decimal("19.0"), Decimal("47.0")),
            ("ath-004", "ATH-2026-004", None, team_volleyball_id, "Outside Hitter", date(2004, 2, 18), "MALE", "ACTIVE", "FULL_MACROS", True, Decimal("191.0"), Decimal("84.0"), Decimal("12.8"), Decimal("73.2")),
            ("ath-005", "ATH-2026-005", None, team_volleyball_id, "Setter", date(2005, 1, 9), "FEMALE", "ACTIVE", "PORTION_BLOCKS", True, Decimal("174.5"), Decimal("63.5"), Decimal("17.5"), Decimal("52.4")),
        ]

        dietitian_id = sid("user-dietitian-a")
        coach_id = sid("user-coach-a")
        staff_id = sid("user-staff-a")

        for (
            key, code, user_id, team_id, pos, dob, sex, status, mode, gam_enabled,
            height, weight, bf, ffm,
        ) in athletes_spec:
            ath_id = sid(key)
            await upsert(
                session,
                AthleteProfile,
                ath_id,
                {
                    "user_id": user_id,
                    "organization_id": org_a_id,
                    "athlete_code": code,
                    "team_id": team_id,
                    "position": pos,
                    "date_of_birth": dob,
                    "biological_sex": sex,
                    "care_status": status,
                    "nutrition_display_mode": mode,
                    "gamification_enabled": gam_enabled,
                    "streak_min_logs_per_day": 2,
                    "dietary_restrictions": [],
                    "allergies": [],
                    "primary_dietitian_id": dietitian_id,
                },
            )
            await session.flush()

            # Anthropometry (2 historical readings per athlete)
            for idx, (days_ago, delta_w) in enumerate([(30, Decimal("0.6")), (0, Decimal("0.0"))]):
                await upsert(
                    session,
                    AthleteAnthropometry,
                    sid(f"{key}-anthro-{idx}"),
                    {
                        "organization_id": org_a_id,
                        "athlete_id": ath_id,
                        "measured_at": today - timedelta(days=days_ago),
                        "height_cm": height,
                        "weight_kg": weight + delta_w,
                        "body_fat_pct": bf,
                        "ffm_kg": ffm,
                        "muscle_mass_kg": (ffm * Decimal("0.56")).quantize(Decimal("0.01")),
                        "method": "INBODY",
                        "recorded_by": dietitian_id,
                    },
                )

            # Care Assignments: Dietitian (detailed) + Coach (summary only, gated by consent) + Staff (summary)
            await upsert(
                session,
                AthleteCareAssignment,
                sid(f"{key}-assign-dietitian"),
                {
                    "organization_id": org_a_id,
                    "athlete_id": ath_id,
                    "staff_user_id": dietitian_id,
                    "assignment_role": "PRIMARY_DIETITIAN",
                    "can_view_detailed_food_logs": True,
                    "can_view_nutrition_summary": True,
                },
            )
            await upsert(
                session,
                AthleteCareAssignment,
                sid(f"{key}-assign-coach"),
                {
                    "organization_id": org_a_id,
                    "athlete_id": ath_id,
                    "staff_user_id": coach_id,
                    "assignment_role": "SC_COACH",
                    "can_view_detailed_food_logs": False,
                    "can_view_nutrition_summary": True,
                },
            )

            await upsert(
                session,
                AthleteCareAssignment,
                sid(f"{key}-assign-staff"),
                {
                    "organization_id": org_a_id,
                    "athlete_id": ath_id,
                    "staff_user_id": staff_id,
                    "assignment_role": "SPORTS_SCIENCE_STAFF",
                    "can_view_detailed_food_logs": False,
                    "can_view_nutrition_summary": True,
                },
            )

            # PDPA Consent (only ATH-2026-001 consents to share summary with coach by default)
            await upsert(
                session,
                DataConsent,
                sid(f"{key}-consent-v1"),
                {
                    "organization_id": org_a_id,
                    "athlete_id": ath_id,
                    "consent_version": CURRENT_CONSENT_VERSION,
                    "share_nutrition_summary_with_coach": code == "ATH-2026-001",
                    "allow_ai_food_processing": True,
                },
            )

            # Fueling Flame Streak row (1:1 with athlete)
            existing_streak = await session.get(AthleteStreak, ath_id)
            streak_vals = {
                "organization_id": org_a_id,
                "current_streak_days": 7 if code == "ATH-2026-001" else 2,
                "longest_streak_days": 12 if code == "ATH-2026-001" else 4,
                "flame_points": 240 if code == "ATH-2026-001" else 65,
                "freeze_shields_count": 2 if code == "ATH-2026-001" else 1,
                "flame_state": "BLAZING" if code == "ATH-2026-001" else "IGNITED",
                "today_qualified_actions": 2 if code == "ATH-2026-001" else 1,
                "last_qualified_date": today if code == "ATH-2026-001" else today - timedelta(days=1),
            }
            if existing_streak is None:
                session.add(AthleteStreak(athlete_id=ath_id, **streak_vals))
            else:
                for k, v in streak_vals.items():
                    setattr(existing_streak, k, v)

        # 5. Global Thai & Sports Nutrition Food Items (65 rows, organization_id=None)
        for item in THAI_FOOD_ITEMS:
            (
                slug, name_th, name_en, source, category, state, factor,
                kcal, pro, cho, fat, fiber, sodium, leucine, servings, supp_meta,
            ) = item
            await upsert(
                session,
                FoodItem,
                sid(f"food-{slug}"),
                {
                    "organization_id": None,
                    "name_th": name_th,
                    "name_en": name_en,
                    "source": source,
                    "category": category,
                    "state": state,
                    "raw_to_cooked_factor": Decimal(factor),
                    "energy_kcal": Decimal(kcal),
                    "protein_g": Decimal(pro),
                    "carbs_g": Decimal(cho),
                    "fat_g": Decimal(fat),
                    "fiber_g": Decimal(fiber),
                    "sodium_mg": Decimal(sodium),
                    "leucine_g": Decimal(leucine),
                    "household_servings": servings,
                    "supplement_meta": supp_meta,
                    "is_verified": True,
                },
            )

        await session.commit()

        result = await session.execute(select(FoodItem))
        food_count = len(result.scalars().all())
        print(
            f"Seed complete (idempotent): 2 orgs, 2 teams, 6 users, "
            f"5 athletes, {food_count} food_items."
        )

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())

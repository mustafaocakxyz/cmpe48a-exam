def question(number, chapter, prompt, choices, correct):
    a, b, c, d = choices
    return {
        "number": number,
        "chapter": chapter,
        "prompt": prompt,
        "choice_a": a,
        "choice_b": b,
        "choice_c": c,
        "choice_d": d,
        "correct": correct,
    }


EXAMS = [
    {
        "title": "TYT Matematik Deneme 1",
        "duration_seconds": 300,
        "questions": [
            question(1, "Gerçek Sayılar", "Aşağıdakilerden hangisi bir tam sayıdır?", ["√4", "√2", "π", "3/2"], "A"),
            question(2, "Gerçek Sayılar", "−7 + 4 işleminin sonucu kaçtır?", ["−3", "3", "−11", "11"], "A"),
            question(3, "Üslü İfadeler", "2³ kaçtır?", ["6", "8", "9", "5"], "B"),
            question(4, "Üslü İfadeler", "5⁰ + 2² kaçtır?", ["4", "6", "5", "9"], "C"),
            question(5, "Problemler", "Bir kalem 12 TL. 6 kalemin tutarı kaç TL’dir?", ["60", "72", "18", "84"], "B"),
            question(6, "Problemler", "36 soruluk bir test 3 eşit günde çözülecektir. Bir günde kaç soru çözülür?", ["9", "15", "18", "12"], "D"),
            question(7, "Sayma", "2 gömlek ve 4 pantolon arasından birer tane seçiliyor. Kaç farklı kombinasyon vardır?", ["6", "8", "4", "16"], "B"),
            question(8, "Sayma", "5 kişilik bir sırada Ayşe başta durmak şartıyla kaç farklı dizilim vardır?", ["24", "120", "5", "20"], "A"),
        ],
    },
    {
        "title": "TYT Matematik Deneme 2",
        "duration_seconds": 300,
        "questions": [
            question(1, "Gerçek Sayılar", "Aşağıdakilerden hangisi bir rasyonel sayıdır?", ["√3", "π", "7/2", "√8"], "C"),
            question(2, "Gerçek Sayılar", "|−6| − 2 işleminin sonucu kaçtır?", ["4", "−4", "8", "−8"], "A"),
            question(3, "Üslü İfadeler", "3² × 3 kaçtır?", ["9", "12", "27", "6"], "C"),
            question(4, "Üslü İfadeler", "10² − 4² kaçtır?", ["96", "84", "60", "36"], "B"),
            question(5, "Problemler", "Bir otobüs 45 km yolu 30 dakikada alıyor. Aynı hızla 90 km kaç dakikada alınır?", ["45", "60", "90", "75"], "B"),
            question(6, "Problemler", "Bir sınıfta 18 öğrenci var. Her biri 2 soru çözüyor. Toplam kaç soru çözülür?", ["20", "36", "16", "40"], "B"),
            question(7, "Sayma", "3 farklı kitaptan 1 tanesi seçilecektir. Kaç seçim vardır?", ["1", "6", "3", "9"], "C"),
            question(8, "Sayma", "Bir parola 2 harf ve ardından 1 rakamdan oluşuyor. Harfler A veya B, rakam 1 veya 2 olabilir. Kaç parola vardır?", ["4", "6", "8", "12"], "C"),
        ],
    },
    {
        "title": "TYT Matematik Deneme 3",
        "duration_seconds": 300,
        "questions": [
            question(1, "Gerçek Sayılar", "0,5 + 1/2 işleminin sonucu kaçtır?", ["1/2", "1", "2", "0,25"], "B"),
            question(2, "Gerçek Sayılar", "−2 × (−5) işleminin sonucu kaçtır?", ["−10", "10", "7", "−7"], "B"),
            question(3, "Üslü İfadeler", "4² kaçtır?", ["8", "12", "16", "6"], "C"),
            question(4, "Üslü İfadeler", "2⁴ − 2³ kaçtır?", ["8", "4", "16", "2"], "A"),
            question(5, "Problemler", "Saat 14.00. 150 dakika sonra saat kaçı gösterir?", ["16.30", "15.30", "17.00", "16.00"], "A"),
            question(6, "Problemler", "Bir öğrenci 20 sorunun 15 tanesini doğru çözüyor. Yanlış sayısı kaçtır?", ["3", "4", "5", "6"], "C"),
            question(7, "Sayma", "4 sandalyeye 4 öğrenci kaç farklı şekilde oturur?", ["16", "12", "24", "8"], "C"),
            question(8, "Sayma", "Bir menüde 2 çorba ve 3 ana yemek var. Bir çorba ve bir ana yemek seçiliyor. Kaç öğün vardır?", ["5", "6", "8", "3"], "B"),
        ],
    },
]


from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal

from students.models import Student
from trainers.models import Trainer
from courses.models import Course


class Command(BaseCommand):
    help = "Create SkillSphere sample students, trainers and courses"

    def handle(self, *args, **kwargs):

        today = timezone.localdate()

        # ==================================
        # TRAINER SAMPLE DATA
        # ==================================

        trainers_data = [
            {
                "trainer_id": "TR001",
                "full_name": "Amruta Deshmukh",
                "email": "amruta.deshmukh@gmail.com",
                "gender": "Female",
                "phone": "9876543210",
                "specialization": "Python Development",
                "qualification": "MCA",
                "experience": 5,
                "joining_date": today - timedelta(days=900),
                "is_active": True,
            },
            {
                "trainer_id": "TR002",
                "full_name": "Mitali Mayekar",
                "email": "mitali.mayekar@gmail.com",
                "gender": "Female",
                "phone": "9876543211",
                "specialization": "Web Development",
                "qualification": "M.Tech",
                "experience": 4,
                "joining_date": today - timedelta(days=700),
                "is_active": True,
            },
            {
                "trainer_id": "TR003",
                "full_name": "Siddharth Verma",
                "email": "siddharth.verma@gmail.com",
                "gender": "Male",
                "phone": "9876543212",
                "specialization": "Data Science",
                "qualification": "M.Sc",
                "experience": 6,
                "joining_date": today - timedelta(days=1200),
                "is_active": True,
            },
            {
                "trainer_id": "TR004",
                "full_name": "Rohan Kulkarni",
                "email": "rohan.kulkarni@gmail.com",
                "gender": "Male",
                "phone": "9876543213",
                "specialization": "Cloud Computing and AWS",
                "qualification": "B.E. Computer Engineering",
                "experience": 7,
                "joining_date": today - timedelta(days=1500),
                "is_active": True,
            },
            {
                "trainer_id": "TR005",
                "full_name": "Neha Joshi",
                "email": "neha.joshi@gmail.com",
                "gender": "Female",
                "phone": "9876543214",
                "specialization": "Database Management and SQL",
                "qualification": "MCA",
                "experience": 5,
                "joining_date": today - timedelta(days=1000),
                "is_active": True,
            },
            {
                "trainer_id": "TR006",
                "full_name": "Shreyas Salunkhe",
                "email": "shreyas.salunkhe@gmail.com",
                "gender": "Male",
                "phone": "9876543215",
                "specialization": "AI and Machine Learning",
                "qualification": "M.Tech Artificial Intelligence",
                "experience": 8,
                "joining_date": today - timedelta(days=1800),
                "is_active": True,
            },
        ]

        for data in trainers_data:
            Trainer.objects.update_or_create(
                trainer_id=data["trainer_id"],
                defaults=data
            )

        self.stdout.write(
            self.style.SUCCESS("6 Trainers created/updated successfully!")
        )

        # ==================================
        # STUDENT SAMPLE DATA
        # ==================================

        students_data = [
            ("ST001", "Yashwant Bhosale", "yashwant.bhosale@gmail.com", "9000000001", "Male", "2002-05-14", "Pune, Maharashtra", "B.Sc Computer Science"),
            ("ST002", "Sakshi Bhosale", "sakshi.bhosale@gmail.com", "9000000002", "Female", "2003-02-20", "Mumbai, Maharashtra", "BCA"),
            ("ST003", "Prathamesh Chavan", "prathamesh.chavan@gmail.com", "9000000003", "Male", "2002-08-11", "Nashik, Maharashtra", "B.Tech IT"),
            ("ST004", "Vaishnavi Salunkhe", "vaishnavi.salunkhe@gmail.com", "9000000004", "Female", "2001-12-05", "Pune, Maharashtra", "B.E Computer Engineering"),
            ("ST005", "Soham Khot", "soham.khot@gmail.com", "9000000005", "Male", "2002-03-17", "Kolhapur, Maharashtra", "BCA"),
            ("ST006", "Mrunal Khot", "mrunal.khot@gmail.com", "9000000006", "Female", "2003-06-22", "Nagpur, Maharashtra", "B.Sc IT"),
            ("ST007", "Parth Mahajan", "parth.mahajan@gmail.com", "9000000007", "Male", "2001-09-09", "Satara, Maharashtra", "B.Tech Computer Science"),
            ("ST008", "Aditi Mahajan", "aditi.mahajan@gmail.com", "9000000008", "Female", "2002-11-13", "Pune, Maharashtra", "BCA"),
            ("ST009", "Tanishq Kadam", "tanishq.kadam@gmail.com", "9000000009", "Male", "2003-01-25", "Sangli, Maharashtra", "B.Sc Computer Science"),
            ("ST010", "Prajakta Kadam", "prajakta.kadam@gmail.com", "9000000010", "Female", "2002-07-19", "Mumbai, Maharashtra", "B.Tech IT"),
            ("ST011", "Ruturaj Sawant", "ruturaj.sawant@gmail.com", "9000000011", "Male", "2001-04-08", "Pune, Maharashtra", "B.E IT"),
            ("ST012", "Gauri Sawant", "gauri.sawant@gmail.com", "9000000012", "Female", "2003-10-16", "Aurangabad, Maharashtra", "BCA"),
            ("ST013", "Harshvardhan Naik", "harshvardhan.naik@gmail.com", "9000000013", "Male", "2002-02-28", "Nashik, Maharashtra", "B.Sc IT"),
            ("ST014", "Maitreyi Naik", "maitreyi.naik@gmail.com", "9000000014", "Female", "2001-06-30", "Thane, Maharashtra", "B.Tech Computer Science"),
            ("ST015", "Swapnil Wagh", "swapnil.wagh@gmail.com", "9000000015", "Male", "2002-12-12", "Pimpri-Chinchwad, Maharashtra", "BCA"),
        ]

        for index, data in enumerate(students_data):

            student_id, full_name, email, phone, gender, dob, address, qualification = data

            Student.objects.update_or_create(
                student_id=student_id,
                defaults={
                    "full_name": full_name,
                    "email": email,
                    "phone": phone,
                    "gender": gender,
                    "date_of_birth": dob,
                    "address": address,
                    "enrollment_date": today - timedelta(days=(index + 1) * 30),
                    "qualification": qualification,
                    "is_active": True,
                }
            )

        self.stdout.write(
            self.style.SUCCESS("15 Students created/updated successfully!")
        )

        # ==================================
        # GET TRAINERS FOR COURSES
        # ==================================

        trainer1 = Trainer.objects.get(trainer_id="TR001")
        trainer2 = Trainer.objects.get(trainer_id="TR002")
        trainer3 = Trainer.objects.get(trainer_id="TR003")
        trainer4 = Trainer.objects.get(trainer_id="TR004")
        trainer5 = Trainer.objects.get(trainer_id="TR005")
        trainer6 = Trainer.objects.get(trainer_id="TR006")

        # ==================================
        # COURSE SAMPLE DATA
        # ==================================

        courses_data = [
            {
                "course_id": "CS001",
                "course_name": "Python Programming: Core to Advanced",
                "description": "Learn Python programming from basics to advanced concepts, OOP and real-world projects.",
                "duration": "3 Months",
                "fees": Decimal("2500.00"),
                "trainer": trainer1,
                "start_date": today + timedelta(days=7),
                "end_date": today + timedelta(days=97),
                "status": "upcoming",
            },
            {
                "course_id": "CS002",
                "course_name": "Applied Machine Learning & Predictive Modeling",
                "description": "Learn machine learning algorithms, model training, prediction and evaluation.",
                "duration": "4 Months",
                "fees": Decimal("5000.00"),
                "trainer": trainer6,
                "start_date": today + timedelta(days=10),
                "end_date": today + timedelta(days=130),
                "status": "upcoming",
            },
            {
                "course_id": "CS003",
                "course_name": "Full-Stack Web Development with Django",
                "description": "Build full-stack web applications using Python, Django, HTML, CSS and JavaScript.",
                "duration": "3 Months",
                "fees": Decimal("3500.00"),
                "trainer": trainer1,
                "start_date": today + timedelta(days=15),
                "end_date": today + timedelta(days=105),
                "status": "upcoming",
            },
            {
                "course_id": "CS004",
                "course_name": "Database Management & SQL",
                "description": "Learn database concepts, SQL queries, joins, normalization and database management.",
                "duration": "2 Months",
                "fees": Decimal("1500.00"),
                "trainer": trainer5,
                "start_date": today + timedelta(days=20),
                "end_date": today + timedelta(days=80),
                "status": "upcoming",
            },
            {
                "course_id": "CS005",
                "course_name": "Data Structures & Algorithms (DSA)",
                "description": "Learn arrays, linked lists, stacks, queues, trees, graphs and problem solving.",
                "duration": "3 Months",
                "fees": Decimal("2500.00"),
                "trainer": trainer1,
                "start_date": today + timedelta(days=25),
                "end_date": today + timedelta(days=115),
                "status": "upcoming",
            },
            {
                "course_id": "CS006",
                "course_name": "Cloud Computing & AWS Foundations",
                "description": "Learn cloud computing concepts, AWS services, deployment and cloud infrastructure basics.",
                "duration": "2 Months",
                "fees": Decimal("3000.00"),
                "trainer": trainer4,
                "start_date": today + timedelta(days=30),
                "end_date": today + timedelta(days=90),
                "status": "upcoming",
            },
            {
                "course_id": "CS007",
                "course_name": "Frontend Development with React.js",
                "description": "Learn HTML, CSS, JavaScript, React components, hooks and frontend application development.",
                "duration": "3 Months",
                "fees": Decimal("2500.00"),
                "trainer": trainer2,
                "start_date": today + timedelta(days=35),
                "end_date": today + timedelta(days=125),
                "status": "upcoming",
            },
            {
                "course_id": "CS008",
                "course_name": "DevOps Engineering & CI/CD",
                "description": "Learn Git, Linux, Docker, CI/CD pipelines and DevOps fundamentals.",
                "duration": "3 Months",
                "fees": Decimal("4500.00"),
                "trainer": trainer4,
                "start_date": today + timedelta(days=40),
                "end_date": today + timedelta(days=130),
                "status": "upcoming",
            },
            {
                "course_id": "CS009",
                "course_name": "Data Analytics with Python & Power BI",
                "description": "Learn Python, Pandas, data visualization, data analysis and Power BI dashboards.",
                "duration": "3 Months",
                "fees": Decimal("3000.00"),
                "trainer": trainer3,
                "start_date": today + timedelta(days=45),
                "end_date": today + timedelta(days=135),
                "status": "upcoming",
            },
            {
                "course_id": "CS010",
                "course_name": "Generative AI & Large Language Models",
                "description": "Understand Generative AI, LLMs, prompt engineering and practical AI applications.",
                "duration": "2 Months",
                "fees": Decimal("4000.00"),
                "trainer": trainer6,
                "start_date": today + timedelta(days=50),
                "end_date": today + timedelta(days=110),
                "status": "upcoming",
            },
        ]

        for data in courses_data:
            Course.objects.update_or_create(
                course_id=data["course_id"],
                defaults=data
            )

        self.stdout.write(
            self.style.SUCCESS("10 Courses created/updated successfully!")
        )

        # ==================================
        # FINAL SUCCESS MESSAGE
        # ==================================

        self.stdout.write(
            self.style.SUCCESS(
                "SkillSphere sample data setup completed successfully!"
            )
        )

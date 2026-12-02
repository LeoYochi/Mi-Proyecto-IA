"""Use test accounts only. locust -f tests/locustfile.py --host http://localhost:8000"""
import os
from locust import HttpUser, task, between

class IdentityLoad(HttpUser):
    wait_time = between(1, 3)
    def on_start(self):
        response = self.client.post('/api/auth/login', json={'workshop': os.environ['LOAD_WORKSHOP'], 'email': os.environ['LOAD_EMAIL'], 'password': os.environ['LOAD_PASSWORD']})
        if response.status_code != 200:
            from locust.exception import StopUser
            raise StopUser()
        self.headers = {'Authorization': 'Bearer '+response.json()['access_token']}
    @task
    def profile(self): self.client.get('/api/me', headers=self.headers)
    @task
    def sessions(self): self.client.get('/api/me/sessions', headers=self.headers)

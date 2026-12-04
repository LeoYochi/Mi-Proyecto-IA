"""Use LOAD_ACCESS_TOKEN from a TOTP session of a test account."""
import os
from locust import HttpUser, task, between

class IdentityLoad(HttpUser):
    wait_time = between(1, 3)
    def on_start(self):
        self.headers = {'Authorization': 'Bearer ' + os.environ['LOAD_ACCESS_TOKEN']}
    @task
    def profile(self): self.client.get('/api/me', headers=self.headers)
    @task
    def sessions(self): self.client.get('/api/me/sessions', headers=self.headers)

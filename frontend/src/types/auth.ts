export interface User {
  id: string
  username: string
  created_at: string
}

export interface AuthTokenResponse {
  access_token: string
  token_type: string
  user: User
}

from functools import wraps

from flask import Flask, g, jsonify, render_template, request, session
from openai import OpenAI

from config import FLASK_SECRET_KEY, OPENROUTER_API_KEY
from recipe import RecipeError, get_recipe_detail, suggest_recipes
from recognition import RecognitionError, recognize_ingredients
from supa import get_client, get_client_for_session

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)


def auth_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "access_token" not in session:
            return jsonify(error="로그인이 필요합니다."), 401

        try:
            supa = get_client_for_session(session["access_token"], session["refresh_token"])
            # set_session()이 만료된 토큰을 감지하면 내부적으로 refresh_token으로 갱신한다.
            # 갱신된(rotate된) 토큰을 세션 쿠키에 다시 저장해두지 않으면, 다음 요청이
            # 이미 사용된 refresh_token으로 재시도하다가 인증이 깨진다.
            fresh_session = supa.auth.get_session()
        except Exception:
            session.clear()
            return jsonify(error="로그인이 만료되었습니다. 다시 로그인해주세요."), 401

        if fresh_session:
            session["access_token"] = fresh_session.access_token
            session["refresh_token"] = fresh_session.refresh_token

        g.supabase = supa
        return view(*args, **kwargs)

    return wrapper


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/recognize")
def recognize():
    file = request.files.get("image")
    if file is None or file.filename == "":
        return jsonify(error="image 파일이 필요합니다."), 400

    try:
        ingredients = recognize_ingredients(file.read(), file.mimetype)
    except RecognitionError as e:
        return jsonify(error=str(e)), 400

    return jsonify(ingredients=ingredients)


@app.post("/api/recipes/suggest")
def recipes_suggest():
    data = request.get_json(silent=True) or {}
    ingredients = data.get("ingredients")
    if not ingredients or not isinstance(ingredients, list):
        return jsonify(error="ingredients 배열이 필요합니다."), 400

    try:
        result = suggest_recipes(ingredients)
    except RecipeError as e:
        return jsonify(error=str(e)), 502

    return jsonify(**result)


@app.post("/api/recipes/detail")
def recipes_detail():
    data = request.get_json(silent=True) or {}
    title = data.get("title")
    ingredients = data.get("ingredients")
    if not title or not ingredients or not isinstance(ingredients, list):
        return jsonify(error="title과 ingredients 배열이 필요합니다."), 400

    try:
        result = get_recipe_detail(title, ingredients)
    except RecipeError as e:
        return jsonify(error=str(e)), 502

    return jsonify(**result)


@app.post("/api/auth/signup")
def auth_signup():
    data = request.get_json(silent=True) or {}
    email, password = data.get("email"), data.get("password")
    if not email or not password:
        return jsonify(error="email과 password가 필요합니다."), 400

    try:
        get_client().auth.sign_up({"email": email, "password": password})
    except Exception as e:
        return jsonify(error=str(e)), 400

    return jsonify(message="가입 요청이 완료되었습니다."), 201


@app.post("/api/auth/login")
def auth_login():
    data = request.get_json(silent=True) or {}
    email, password = data.get("email"), data.get("password")
    if not email or not password:
        return jsonify(error="email과 password가 필요합니다."), 400

    try:
        result = get_client().auth.sign_in_with_password({"email": email, "password": password})
    except Exception:
        return jsonify(error="이메일 또는 비밀번호가 올바르지 않습니다."), 401

    session["access_token"] = result.session.access_token
    session["refresh_token"] = result.session.refresh_token
    session["user_id"] = result.user.id

    return jsonify(user_id=result.user.id, email=result.user.email)


@app.post("/api/auth/logout")
def auth_logout():
    session.clear()
    return jsonify(message="로그아웃 되었습니다.")


@app.post("/api/recipes/save")
@auth_required
def recipes_save():
    data = request.get_json(silent=True) or {}
    recipe = data.get("recipe")
    ingredients_snapshot = data.get("ingredients_snapshot")
    memo = data.get("memo")

    if not isinstance(recipe, dict) or not recipe.get("title") or not isinstance(ingredients_snapshot, list):
        return jsonify(error="recipe(Step 2 결과)와 ingredients_snapshot 배열이 필요합니다."), 400

    supa = g.supabase
    row = {
        "user_id": session["user_id"],
        "title": recipe["title"],
        "ingredients_snapshot": ingredients_snapshot,
        "recipe_detail": recipe,
        "memo": memo,
    }
    try:
        result = supa.table("saved_recipes").insert(row).execute()
    except Exception as e:
        return jsonify(error=f"저장에 실패했습니다: {e}"), 502

    return jsonify(saved=result.data[0]), 201


@app.get("/api/recipes/saved")
@auth_required
def recipes_saved():
    supa = g.supabase
    result = supa.table("saved_recipes").select("*").order("created_at", desc=True).execute()
    return jsonify(recipes=result.data)


@app.delete("/api/recipes/saved/<recipe_id>")
@auth_required
def recipes_delete(recipe_id):
    supa = g.supabase
    supa.table("saved_recipes").delete().eq("id", recipe_id).execute()
    return jsonify(message="삭제되었습니다.")


@app.post("/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = data.get("message")
    if not message:
        return jsonify(error="message 필드가 필요합니다."), 400

    response = client.chat.completions.create(
        model="openai/gpt-4o-mini",
        messages=[{"role": "user", "content": message}],
    )
    return jsonify(reply=response.choices[0].message.content)


if __name__ == "__main__":
    app.run(debug=True)

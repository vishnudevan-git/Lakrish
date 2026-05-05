"""
LaKrish Mart — Multi-Role Telegram Bot
Supports: Supplier, Distributor, Customer
Run: python telegram_bot/bot.py
"""
import os, sys, django, logging, asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

from django.conf import settings
from asgiref.sync import sync_to_async
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, KeyboardButton, WebAppInfo
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, filters, ContextTypes
)

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.WARNING)

# States
LINK_USER, LINK_PASS = range(2)
ADD_NAME, ADD_CAT, ADD_STOCK, ADD_UNIT, ADD_PRICE, ADD_PACKS = range(10, 16)
EDIT_SEL, EDIT_VAL = range(20, 22)
STOCK_SEL, STOCK_VAL = range(30, 32)
DIST_ORDER_SEL, DIST_STATUS_SEL = range(40, 42)
REWARD_SEL, REWARD_PTS, REWARD_NOTE = range(50, 53)

# ── Menus ─────────────────────────────────────────────────────────────────────

def menu(role='supplier'):
    # IMPORTANT: Web Apps require HTTPS. For local testing, use an ngrok URL.
    webapp_url = "https://your-secure-domain.com/"  # Change this to your actual HTTPS URL!
    webapp_btn = KeyboardButton(text="🌐 Open Mini App", web_app=WebAppInfo(url=webapp_url))

    if role == 'distributor':
        return ReplyKeyboardMarkup([
            [webapp_btn],
            ['📋 Orders', '🚚 Update Delivery'],
            ['👥 Customers', '🎁 Give Rewards'],
            ['💰 Earnings', '📦 My Stock'],
            ['❓ Help'],
        ], resize_keyboard=True)
    elif role == 'customer':
        return ReplyKeyboardMarkup([
            [webapp_btn],
            ['📦 My Orders', '🔍 Track Order'],
            ['🎁 My Rewards', '🛒 Cart Status'],
            ['❓ Help'],
        ], resize_keyboard=True)
    else:  # supplier
        return ReplyKeyboardMarkup([
            [webapp_btn],
            ['📦 My Products', '➕ Add Product'],
            ['💰 Edit Price', '📊 Update Stock'],
            ['🧾 Orders', '💵 Earnings'],
            ['❓ Help'],
        ], resize_keyboard=True)

MENU_BUTTONS = {
    'supplier': ['📦 My Products','➕ Add Product','💰 Edit Price','📊 Update Stock','🧾 Orders','💵 Earnings','❓ Help'],
    'distributor': ['📋 Orders','🚚 Update Delivery','👥 Customers','🎁 Give Rewards','💰 Earnings','📦 My Stock','❓ Help'],
    'customer': ['📦 My Orders','🔍 Track Order','🎁 My Rewards','🛒 Cart Status','❓ Help'],
}
ALL_MENU = [b for btns in MENU_BUTTONS.values() for b in btns]
MENU_FILTER = filters.Regex('^(' + '|'.join(ALL_MENU) + ')$')

def not_linked():
    return "❌ Not linked.\n\nSend: `/link username password`"

# ── DB Helpers ────────────────────────────────────────────────────────────────

@sync_to_async
def db_get_user(tid):
    from accounts.models import User
    try:
        u = User.objects.get(telegram_id=tid)
        roles = u.get_roles_list()
        for r in ['supplier','distributor','customer']:
            if r in roles:
                try:
                    if r=='supplier': name=u.supplier_profile.company_name
                    elif r=='distributor': name=u.distributor_profile.company_name
                    else: name=u.get_full_name() or u.username
                except: name=u.username
                return u, r, name
        return u, u.role, u.username
    except: return None, None, None

@sync_to_async
def db_auth(username, password, tid):
    from accounts.backends import CaseInsensitiveBackend
    u = CaseInsensitiveBackend().authenticate(request=None, username=username, password=password)
    if not u: return None,'invalid',None
    roles = u.get_roles_list()
    role = next((r for r in ['supplier','distributor','customer'] if r in roles), None)
    if not role: return None,'no_role',None
    u.telegram_id = tid
    u.save(update_fields=['telegram_id'])
    try:
        if role=='supplier': name=u.supplier_profile.company_name
        elif role=='distributor': name=u.distributor_profile.company_name
        else: name=u.get_full_name() or u.username
    except: name=u.username
    return u, role, name

@sync_to_async
def db_unlink(tid):
    from accounts.models import User
    try:
        u=User.objects.get(telegram_id=tid); u.telegram_id=None; u.save(update_fields=['telegram_id']); return True
    except: return False

# Supplier
@sync_to_async
def db_sup_products(tid):
    from accounts.models import User
    try:
        u=User.objects.get(telegram_id=tid); sup=u.supplier_profile
        result=[]
        for p in sup.products.filter(is_deleted=False).prefetch_related('variants')[:10]:
            vs=[(v.label,str(v.selling_price),v.stock) for v in p.variants.filter(is_active=True)[:3]]
            result.append((p.name,p.status,vs))
        return result
    except: return []

@sync_to_async
def db_categories():
    from products.models import Category
    return [(c.pk,c.name) for c in Category.objects.all()]

@sync_to_async
def db_create_product(tid, name, cat_pk, stock, unit, price, variants_data):
    from accounts.models import User
    from products.models import Product, ProductVariant, Category
    from decimal import Decimal
    u=User.objects.get(telegram_id=tid); sup=u.supplier_profile
    cat=Category.objects.get(pk=cat_pk)
    mg=int(float(stock)*1000) if unit in ['kg','litre'] else int(float(stock))
    mu='g' if unit in ['kg','g'] else ('ml' if unit in ['litre','ml'] else 'qty')
    ppb=Decimal(str(price)); div=100 if unit=='qty' else 1000; ppu=ppb/div
    p=Product.objects.create(supplier=sup,category=cat,name=name,status='pending',
        master_stock_grams=mg,master_unit=mu,master_price_per_unit=ppu,pricing_mode='auto')
    created=[]
    for label,us in variants_data:
        pr=round(ppu*Decimal(str(us)),2); st=mg//us if us else 0
        ProductVariant.objects.create(product=p,label=label,selling_price=pr,mrp=pr,stock=st,unit_grams=us,is_active=True)
        created.append((label,str(pr),st))
    return p.name,cat.name,created

@sync_to_async
def db_sup_variants(tid):
    from accounts.models import User
    from products.models import ProductVariant
    try:
        u=User.objects.get(telegram_id=tid); sup=u.supplier_profile
        return [(v.pk,v.product.name,v.label,str(v.selling_price),v.stock)
                for v in ProductVariant.objects.filter(product__supplier=sup,is_active=True,product__is_deleted=False).select_related('product')[:20]]
    except: return []

@sync_to_async
def db_update_price(vpk, price):
    from products.models import ProductVariant
    from decimal import Decimal
    v=ProductVariant.objects.get(pk=vpk); old=str(v.selling_price)
    v.selling_price=Decimal(str(price)); v.save()
    return v.product.name,v.label,old

@sync_to_async
def db_update_stock(vpk, qty):
    from products.models import ProductVariant
    v=ProductVariant.objects.get(pk=vpk); old=v.stock; v.stock=qty; v.save()
    return v.product.name,v.label,old

@sync_to_async
def db_sup_orders(tid):
    from accounts.models import User
    from orders.models import OrderItem
    try:
        u=User.objects.get(telegram_id=tid); sup=u.supplier_profile
        return [(i.order.id,i.product.name,i.variant_label,i.quantity,str(i.price),
                 i.order.status,i.order.created_at.strftime('%d %b'))
                for i in OrderItem.objects.filter(product__supplier=sup).select_related('order','product').order_by('-order__created_at')[:10]]
    except: return []

@sync_to_async
def db_sup_earnings(tid):
    from accounts.models import User
    from payments.models import Commission
    from django.db.models import Sum
    try:
        u=User.objects.get(telegram_id=tid); sup=u.supplier_profile
        total=Commission.objects.filter(supplier=sup).aggregate(t=Sum('amount'))['t'] or 0
        paid=Commission.objects.filter(supplier=sup,order_item__order__status='delivered').aggregate(t=Sum('amount'))['t'] or 0
        return float(total),float(paid),float(sup.commission_rate)
    except: return 0,0,0

# Distributor
@sync_to_async
def db_dist_orders(tid, status=''):
    from accounts.models import User
    from orders.models import Order
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        qs=Order.objects.filter(distributor=dist).select_related('customer').order_by('-created_at')
        if status: qs=qs.filter(status=status)
        result=[]
        for o in qs[:15]:
            margin=sum(i.distributor_margin() for i in o.items.all())
            result.append((o.pk,o.customer.get_full_name() or o.customer.username,
                           str(o.total_amount),o.status,o.created_at.strftime('%d %b'),float(margin)))
        return result
    except: return []

@sync_to_async
def db_dist_update_order(tid, opk, status):
    from accounts.models import User
    from orders.models import Order
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        o=Order.objects.get(pk=opk,distributor=dist); o.status=status; o.save()
        if status=='delivered':
            try: o.payment.status='paid'; o.payment.save()
            except: pass
        return True,o.customer.get_full_name() or o.customer.username
    except Exception as e: return False,str(e)

@sync_to_async
def db_dist_customers(tid):
    from accounts.models import User
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        return [(c.pk,c.get_full_name() or c.username,c.phone or '—',
                 c.orders.filter(status='delivered').count())
                for c in dist.customers.filter(is_deleted=False)[:15]]
    except: return []

@sync_to_async
def db_dist_earnings(tid):
    from accounts.models import User
    from orders.models import OrderItem
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        items=OrderItem.objects.filter(order__distributor=dist,order__status='delivered')
        margin=sum(i.distributor_margin() for i in items)
        delivery=sum(o.delivery_charge for o in dist.orders.filter(status='delivered'))
        pending=dist.orders.filter(status__in=['pending','confirmed','admin_picked','at_distributor','out_for_delivery']).count()
        return float(margin),float(delivery),float(margin+delivery),pending
    except: return 0,0,0,0

@sync_to_async
def db_dist_stock(tid):
    from accounts.models import User
    from distributors.models import DistributorStock
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        return [(s.variant.product.name,s.variant.label,s.quantity)
                for s in DistributorStock.objects.filter(distributor=dist).select_related('variant__product')[:20]]
    except: return []

@sync_to_async
def db_dist_reward_customers(tid):
    from accounts.models import User
    from distributors.reward_models import RewardPoints
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        return [(rp.customer.pk,rp.customer.get_full_name() or rp.customer.username,rp.balance)
                for rp in RewardPoints.objects.filter(distributor=dist).select_related('customer').order_by('-balance')[:15]]
    except: return []

@sync_to_async
def db_dist_give_reward(tid, cust_pk, points, note):
    from accounts.models import User
    from distributors.rewards import allocate_points
    try:
        u=User.objects.get(telegram_id=tid); dist=u.distributor_profile
        cust=User.objects.get(pk=cust_pk,distributor=dist)
        allocate_points(dist,cust,points,note=note or 'Given via Telegram bot')
        return True,cust.get_full_name() or cust.username
    except Exception as e: return False,str(e)

# Customer
@sync_to_async
def db_cust_orders(tid):
    from accounts.models import User
    from orders.models import Order
    try:
        u=User.objects.get(telegram_id=tid)
        return [(o.pk,str(o.total_amount),o.status,o.created_at.strftime('%d %b'),o.items.count())
                for o in Order.objects.filter(customer=u).order_by('-created_at')[:10]]
    except: return []

@sync_to_async
def db_cust_track(tid, order_id):
    from accounts.models import User
    from orders.models import Order
    try:
        u=User.objects.get(telegram_id=tid)
        o=Order.objects.get(pk=order_id,customer=u)
        items=[(i.product.name,i.variant_label,i.quantity,str(i.price)) for i in o.items.all()]
        return o.status,o.get_status_display(),str(o.total_amount),o.address,o.fulfillment_source,items
    except: return None,None,None,None,None,[]

@sync_to_async
def db_cust_rewards(tid):
    from accounts.models import User
    from distributors.reward_models import RewardPoints, RewardTransaction
    try:
        u=User.objects.get(telegram_id=tid)
        if not u.distributor: return 0,'No distributor',[]
        try:
            rp=RewardPoints.objects.get(customer=u,distributor=u.distributor)
            txns=[(t.transaction_type,t.points,t.created_at.strftime('%d %b')) for t in rp.transactions.order_by('-created_at')[:5]]
            return rp.balance,u.distributor.company_name,txns
        except: return 0,u.distributor.company_name,[]
    except: return 0,'—',[]

@sync_to_async
def db_cust_cart(tid):
    from accounts.models import User
    from cart.models import Cart
    try:
        u=User.objects.get(telegram_id=tid)
        items=Cart.objects.filter(customer=u).select_related('variant__product')
        if not items.exists(): return []
        dist=u.distributor
        return [(i.variant.product.name,i.variant.label,i.quantity,str(i.subtotal(dist))) for i in items]
    except: return []

# ── /start /link /unlink ──────────────────────────────────────────────────────

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,name = await db_get_user(update.effective_user.id)
    if role:
        await update.message.reply_text(f"👋 Welcome back, *{name}* ({role.title()})\n\nWhat would you like to do?",
            parse_mode='Markdown', reply_markup=menu(role))
    else:
        await update.message.reply_text(
            "🌿 *LaKrish Mart Bot*\n\nSuppliers, Distributors & Customers can use this bot.\n\n"
            "Link your account:\n`/link username password`", parse_mode='Markdown')

async def link_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    args=ctx.args
    if len(args)>=2: return await _do_link(update,ctx,args[0],' '.join(args[1:]))
    if len(args)==1: ctx.user_data['lu']=args[0]; await update.message.reply_text("Enter your password:"); return LINK_PASS
    await update.message.reply_text("Enter your username\n_(or: /link username password)_", parse_mode='Markdown')
    return LINK_USER

async def link_user(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data['lu']=update.message.text.strip()
    await update.message.reply_text("Enter your password:")
    return LINK_PASS

async def link_pass(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    return await _do_link(update,ctx,ctx.user_data.get('lu',''),update.message.text.strip())

async def _do_link(update,ctx,username,password):
    u,role,name = await db_auth(username,password,update.effective_user.id)
    if role=='invalid':
        await update.message.reply_text("❌ Invalid credentials.\n\nTry: /link username password"); return ConversationHandler.END
    if role=='no_role':
        await update.message.reply_text("❌ This account type cannot use the bot."); return ConversationHandler.END
    await update.message.reply_text(f"✅ Linked as *{name}* ({role.title()})\n\nUse the menu below.",
        parse_mode='Markdown', reply_markup=menu(role))
    return ConversationHandler.END

async def unlink(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ok=await db_unlink(update.effective_user.id)
    await update.message.reply_text("✅ Account unlinked." if ok else "No account linked.")

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.clear()
    u,role,_ = await db_get_user(update.effective_user.id)
    await update.message.reply_text("❌ Cancelled.", reply_markup=menu(role or 'supplier'))
    return ConversationHandler.END

async def menu_interrupt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.clear()
    return await route(update,ctx)

# ── SUPPLIER handlers ─────────────────────────────────────────────────────────

async def sup_products(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='supplier': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    products=await db_sup_products(update.effective_user.id)
    if not products: return await update.message.reply_text("No products yet. Use ➕ Add Product.")
    msg="📦 *Your Products:*\n\n"
    for name,status,vs in products:
        icon='✅' if status=='approved' else '⏳' if status=='pending' else '❌'
        msg+=f"{icon} *{name}*\n"
        for label,price,stock in vs: msg+=f"   • {label} — ₹{price} (stock:{stock})\n"
        msg+="\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def sup_add_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='supplier': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    cats=await db_categories()
    ctx.user_data['add']={}; ctx.user_data['cats']={str(i+1):(pk,n) for i,(pk,n) in enumerate(cats)}
    await update.message.reply_text("➕ *Add Product*\n\nStep 1: Product name:",parse_mode='Markdown')
    return ADD_NAME

async def add_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data['add']['name']=update.message.text.strip()
    cats=ctx.user_data['cats']
    await update.message.reply_text("Step 2: Category:\n\n"+"\n".join(f"{k}. {v[1]}" for k,v in cats.items())+"\n\nReply with number:")
    return ADD_CAT

async def add_cat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c=update.message.text.strip(); cats=ctx.user_data['cats']
    if c not in cats: await update.message.reply_text("Invalid. Reply with number:"); return ADD_CAT
    ctx.user_data['add']['cat_pk']=cats[c][0]
    await update.message.reply_text("Step 3: Total stock (e.g. 100):"); return ADD_STOCK

async def add_stock(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try: ctx.user_data['add']['stock']=float(update.message.text.strip())
    except: await update.message.reply_text("Enter a number:"); return ADD_STOCK
    await update.message.reply_text("Step 4: Unit?",
        reply_markup=ReplyKeyboardMarkup([['kg','g'],['litre','ml'],['qty']],resize_keyboard=True,one_time_keyboard=True))
    return ADD_UNIT

async def add_unit(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u=update.message.text.strip().lower()
    if u not in ['kg','g','litre','ml','qty']: await update.message.reply_text("Choose: kg g litre ml qty"); return ADD_UNIT
    ctx.user_data['add']['unit']=u
    lbl={'kg':'per kg','g':'per kg','litre':'per litre','ml':'per litre','qty':'per 100 pcs'}
    await update.message.reply_text(f"Step 5: Price (₹ {lbl[u]}):"); return ADD_PRICE

async def add_price(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try: ctx.user_data['add']['price']=float(update.message.text.strip())
    except: await update.message.reply_text("Enter a number:"); return ADD_PRICE
    ex={'kg':'250g, 500g, 1kg','g':'50g, 100g, 250g','litre':'100ml, 500ml, 1L','ml':'50ml, 100ml, 250ml','qty':'1pc, 5pcs, 10pcs'}
    await update.message.reply_text(f"Step 6: Pack sizes\nExample: `{ex.get(ctx.user_data['add']['unit'],'250g, 500g')}`",parse_mode='Markdown')
    return ADD_PACKS

async def add_packs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    UM={'0.5g':0.5,'1g':1,'2g':2,'5g':5,'10g':10,'20g':20,'25g':25,'50g':50,'100g':100,'250g':250,'500g':500,
        '1kg':1000,'2kg':2000,'5kg':5000,'10kg':10000,'5ml':5,'10ml':10,'25ml':25,'50ml':50,'100ml':100,
        '250ml':250,'500ml':500,'1l':1000,'1L':1000,'2l':2000,'5l':5000,
        '1pc':1,'2pcs':2,'5pcs':5,'10pcs':10,'25pcs':25,'50pcs':50,'100pcs':100}
    raw=[p.strip().lower().replace(' ','') for p in update.message.text.split(',')]
    vd=[(r,UM[r]) for r in raw if r in UM]
    if not vd: await update.message.reply_text("Could not parse. Try: `250g, 500g, 1kg`",parse_mode='Markdown'); return ADD_PACKS
    d=ctx.user_data['add']
    pn,cn,created=await db_create_product(update.effective_user.id,d['name'],d['cat_pk'],d['stock'],d['unit'],d['price'],vd)
    msg=f"✅ *{pn}* added!\nCategory: {cn}\nStatus: ⏳ Pending approval\n\n"
    for label,price,stock in created: msg+=f"• {label} — ₹{price} (stock:{stock})\n"
    u,role,_ = await db_get_user(update.effective_user.id)
    await update.message.reply_text(msg,parse_mode='Markdown',reply_markup=menu(role))
    ctx.user_data.clear(); return ConversationHandler.END

async def sup_edit_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='supplier': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    vs=await db_sup_variants(update.effective_user.id)
    if not vs: return await update.message.reply_text("No variants found.")
    ctx.user_data['ev']={str(i+1):v for i,v in enumerate(vs)}
    msg="💰 *Edit Price*\n\n"+"\n".join(f"{k}. {v[1]} — {v[2]} (₹{v[3]})" for k,v in ctx.user_data['ev'].items())+"\n\nReply with number:"
    await update.message.reply_text(msg,parse_mode='Markdown'); return EDIT_SEL

async def edit_sel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c=update.message.text.strip(); ev=ctx.user_data.get('ev',{})
    if c not in ev: await update.message.reply_text("Invalid. Reply with number:"); return EDIT_SEL
    pk,pn,label,price,stock=ev[c]; ctx.user_data['epk']=pk
    await update.message.reply_text(f"*{pn} — {label}*\nCurrent: ₹{price}\n\nNew price (₹):",parse_mode='Markdown'); return EDIT_VAL

async def edit_val(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try: np=float(update.message.text.strip())
    except: await update.message.reply_text("Enter a valid number:"); return EDIT_VAL
    pn,label,old=await db_update_price(ctx.user_data['epk'],np)
    u,role,_ = await db_get_user(update.effective_user.id)
    await update.message.reply_text(f"✅ *{pn} — {label}*\n₹{old} → ₹{np}",parse_mode='Markdown',reply_markup=menu(role))
    ctx.user_data.clear(); return ConversationHandler.END

async def sup_stock_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='supplier': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    vs=await db_sup_variants(update.effective_user.id)
    if not vs: return await update.message.reply_text("No variants found.")
    ctx.user_data['sv']={str(i+1):v for i,v in enumerate(vs)}
    msg="📊 *Update Stock*\n\n"+"\n".join(f"{k}. {v[1]} — {v[2]} (stock:{v[4]}{'⚠️' if v[4]<=10 else ''})" for k,v in ctx.user_data['sv'].items())+"\n\nReply with number:"
    await update.message.reply_text(msg,parse_mode='Markdown'); return STOCK_SEL

async def stock_sel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c=update.message.text.strip(); sv=ctx.user_data.get('sv',{})
    if c not in sv: await update.message.reply_text("Invalid. Reply with number:"); return STOCK_SEL
    pk,pn,label,price,stock=sv[c]; ctx.user_data['spk']=pk
    await update.message.reply_text(f"*{pn} — {label}*\nCurrent: {stock}\n\nNew quantity:",parse_mode='Markdown'); return STOCK_VAL

async def stock_val(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try: ns=int(update.message.text.strip()); assert ns>=0
    except: await update.message.reply_text("Enter a valid positive number:"); return STOCK_VAL
    pn,label,old=await db_update_stock(ctx.user_data['spk'],ns)
    u,role,_ = await db_get_user(update.effective_user.id)
    await update.message.reply_text(f"✅ *{pn} — {label}*\n{old} → {ns} units",parse_mode='Markdown',reply_markup=menu(role))
    ctx.user_data.clear(); return ConversationHandler.END

async def sup_orders(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='supplier': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    items=await db_sup_orders(update.effective_user.id)
    if not items: return await update.message.reply_text("No orders yet.")
    msg="🧾 *Recent Orders:*\n\n"
    for oid,pn,vl,qty,price,status,date in items:
        icon={'delivered':'✅','pending':'⏳','cancelled':'❌'}.get(status,'🔄')
        msg+=f"{icon} #{oid} {pn} {vl} ×{qty} ₹{price} · {date}\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def sup_earnings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='supplier': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    total,paid,rate=await db_sup_earnings(update.effective_user.id)
    await update.message.reply_text(f"💵 *Earnings*\n\nTotal: ₹{total:.2f}\nPaid: ₹{paid:.2f}\nPending: ₹{total-paid:.2f}\nRate: {rate}%",parse_mode='Markdown')

# ── DISTRIBUTOR handlers ──────────────────────────────────────────────────────

async def dist_orders(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='distributor': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    orders=await db_dist_orders(update.effective_user.id)
    if not orders: return await update.message.reply_text("No orders yet.")
    msg="📋 *Your Orders:*\n\n"
    for opk,cname,total,status,date,margin in orders:
        icon={'delivered':'✅','pending':'⏳','cancelled':'❌','out_for_delivery':'🚚'}.get(status,'🔄')
        msg+=f"{icon} #{opk} {cname} ₹{total} margin:₹{margin:.0f} · {date}\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def dist_update_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='distributor': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    orders=await db_dist_orders(update.effective_user.id)
    active=[o for o in orders if o[3] not in ['delivered','cancelled']]
    if not active: return await update.message.reply_text("No active orders to update.")
    ctx.user_data['do']={str(i+1):o for i,o in enumerate(active)}
    msg="🚚 *Update Delivery*\n\n"+"\n".join(f"{k}. #{v[0]} {v[1]} — {v[3]}" for k,v in ctx.user_data['do'].items())+"\n\nReply with number:"
    await update.message.reply_text(msg,parse_mode='Markdown'); return DIST_ORDER_SEL

async def dist_order_sel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c=update.message.text.strip(); do=ctx.user_data.get('do',{})
    if c not in do: await update.message.reply_text("Invalid. Reply with number:"); return DIST_ORDER_SEL
    ctx.user_data['dopk']=do[c][0]
    await update.message.reply_text("New status?",
        reply_markup=ReplyKeyboardMarkup([['out_for_delivery'],['delivered'],['cancelled']],resize_keyboard=True,one_time_keyboard=True))
    return DIST_STATUS_SEL

async def dist_status_sel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ns=update.message.text.strip()
    if ns not in ['out_for_delivery','delivered','cancelled']:
        await update.message.reply_text("Choose from the buttons:"); return DIST_STATUS_SEL
    ok,cname=await db_dist_update_order(update.effective_user.id,ctx.user_data['dopk'],ns)
    u,role,_ = await db_get_user(update.effective_user.id)
    if ok: await update.message.reply_text(f"✅ Order #{ctx.user_data['dopk']} → *{ns}*\nCustomer: {cname}",parse_mode='Markdown',reply_markup=menu(role))
    else: await update.message.reply_text(f"❌ Error: {cname}",reply_markup=menu(role))
    ctx.user_data.clear(); return ConversationHandler.END

async def dist_customers(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='distributor': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    customers=await db_dist_customers(update.effective_user.id)
    if not customers: return await update.message.reply_text("No customers yet.")
    msg="👥 *Your Customers:*\n\n"
    for pk,name,phone,orders in customers:
        msg+=f"• *{name}* | {phone} | {orders} orders\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def dist_earnings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='distributor': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    margin,delivery,total,pending=await db_dist_earnings(update.effective_user.id)
    await update.message.reply_text(
        f"💰 *Earnings*\n\nProduct Margin: ₹{margin:.2f}\nDelivery Charges: ₹{delivery:.2f}\nTotal: ₹{total:.2f}\n\nPending Orders: {pending}",
        parse_mode='Markdown')

async def dist_stock(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='distributor': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    stock=await db_dist_stock(update.effective_user.id)
    if not stock: return await update.message.reply_text("No stock recorded yet.")
    msg="📦 *My Stock:*\n\n"
    for pn,label,qty in stock:
        warn=' ⚠️' if 0<qty<=10 else (' ❌' if qty==0 else '')
        msg+=f"• {pn} {label}: {qty} units{warn}\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def dist_reward_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='distributor': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    customers=await db_dist_reward_customers(update.effective_user.id)
    if not customers: return await update.message.reply_text("No customers with reward points yet.")
    ctx.user_data['rc']={str(i+1):(pk,name,bal) for i,(pk,name,bal) in enumerate(customers)}
    msg="🎁 *Give Reward Points*\n\n"+"\n".join(f"{k}. {v[1]} (balance: ₹{v[2]})" for k,v in ctx.user_data['rc'].items())+"\n\nReply with number:"
    await update.message.reply_text(msg,parse_mode='Markdown'); return REWARD_SEL

async def reward_sel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c=update.message.text.strip(); rc=ctx.user_data.get('rc',{})
    if c not in rc: await update.message.reply_text("Invalid. Reply with number:"); return REWARD_SEL
    ctx.user_data['rcpk']=rc[c][0]; ctx.user_data['rcname']=rc[c][1]
    await update.message.reply_text(f"How many points (₹) to give to *{rc[c][1]}*?",parse_mode='Markdown'); return REWARD_PTS

async def reward_pts(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try: pts=int(update.message.text.strip()); assert pts>0
    except: await update.message.reply_text("Enter a positive number:"); return REWARD_PTS
    ctx.user_data['rpts']=pts
    await update.message.reply_text(f"Note (optional, or send 0):"); return REWARD_NOTE

async def reward_note(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    note=update.message.text.strip(); note='' if note=='0' else note
    ok,name=await db_dist_give_reward(update.effective_user.id,ctx.user_data['rcpk'],ctx.user_data['rpts'],note)
    u,role,_ = await db_get_user(update.effective_user.id)
    if ok: await update.message.reply_text(f"✅ ₹{ctx.user_data['rpts']} reward points given to *{name}*!",parse_mode='Markdown',reply_markup=menu(role))
    else: await update.message.reply_text(f"❌ Error: {name}",reply_markup=menu(role))
    ctx.user_data.clear(); return ConversationHandler.END

# ── CUSTOMER handlers ─────────────────────────────────────────────────────────

async def cust_orders(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='customer': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    orders=await db_cust_orders(update.effective_user.id)
    if not orders: return await update.message.reply_text("No orders yet.")
    msg="📦 *My Orders:*\n\n"
    for opk,total,status,date,items in orders:
        icon={'delivered':'✅','pending':'⏳','cancelled':'❌','out_for_delivery':'🚚'}.get(status,'🔄')
        msg+=f"{icon} #{opk} ₹{total} · {items} items · {date}\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def cust_track(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='customer': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    orders=await db_cust_orders(update.effective_user.id)
    if not orders: return await update.message.reply_text("No orders to track.")
    ctx.user_data['track_orders']={str(i+1):o for i,o in enumerate(orders)}
    msg="🔍 *Track Order*\n\n"+"\n".join(f"{k}. #{v[0]} ₹{v[1]} — {v[2]}" for k,v in ctx.user_data['track_orders'].items())+"\n\nReply with number:"
    await update.message.reply_text(msg,parse_mode='Markdown')

async def cust_rewards(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='customer': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    balance,dist_name,txns=await db_cust_rewards(update.effective_user.id)
    msg=f"🎁 *Reward Points*\n\nDistributor: {dist_name}\nBalance: *₹{balance}*\n\n"
    if txns:
        msg+="Recent transactions:\n"
        for ttype,pts,date in txns:
            sign='+' if pts>0 else ''
            msg+=f"• {sign}₹{pts} ({ttype}) · {date}\n"
    else: msg+="No transactions yet."
    await update.message.reply_text(msg,parse_mode='Markdown')

async def cust_cart(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role!='customer': return await update.message.reply_text(not_linked(),parse_mode='Markdown')
    items=await db_cust_cart(update.effective_user.id)
    if not items: return await update.message.reply_text("🛒 Your cart is empty.")
    msg="🛒 *Cart:*\n\n"
    for pn,label,qty,subtotal in items: msg+=f"• {pn} {label} ×{qty} = ₹{subtotal}\n"
    await update.message.reply_text(msg,parse_mode='Markdown')

# ── Help & routing ────────────────────────────────────────────────────────────

async def help_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u,role,_ = await db_get_user(update.effective_user.id)
    if role=='supplier':
        msg=("❓ *Supplier Help*\n\n"
             "📦 My Products — View all products\n➕ Add Product — Add new product\n"
             "💰 Edit Price — Change variant price\n📊 Update Stock — Update quantity\n"
             "🧾 Orders — Recent order items\n💵 Earnings — Commission summary\n\n"
             "/link — Connect account\n/unlink — Disconnect")
    elif role=='distributor':
        msg=("❓ *Distributor Help*\n\n"
             "📋 Orders — View all orders with margin\n🚚 Update Delivery — Change order status\n"
             "👥 Customers — List your customers\n🎁 Give Rewards — Give reward points\n"
             "💰 Earnings — Margin & delivery earnings\n📦 My Stock — Buffer stock levels\n\n"
             "/link — Connect account\n/unlink — Disconnect")
    else:
        msg=("❓ *Customer Help*\n\n"
             "📦 My Orders — View order history\n🔍 Track Order — Check order status\n"
             "🎁 My Rewards — Reward points balance\n🛒 Cart Status — View current cart\n\n"
             "/link — Connect account\n/unlink — Disconnect")
    await update.message.reply_text(msg,parse_mode='Markdown')

async def route(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text=update.message.text
    u,role,_ = await db_get_user(update.effective_user.id)
    handlers={
        # Supplier
        '📦 My Products':sup_products,'➕ Add Product':sup_add_start,
        '💰 Edit Price':sup_edit_start,'📊 Update Stock':sup_stock_start,
        '🧾 Orders':sup_orders,'💵 Earnings':sup_earnings,
        # Distributor
        '📋 Orders':dist_orders,'🚚 Update Delivery':dist_update_start,
        '👥 Customers':dist_customers,'🎁 Give Rewards':dist_reward_start,
        '💰 Earnings':dist_earnings,'📦 My Stock':dist_stock,
        # Customer
        '📦 My Orders':cust_orders,'🔍 Track Order':cust_track,
        '🎁 My Rewards':cust_rewards,'🛒 Cart Status':cust_cart,
        # Common
        '❓ Help':help_cmd,
    }
    if text in handlers: return await handlers[text](update,ctx)
    await update.message.reply_text("Use the menu buttons or /help",reply_markup=menu(role or 'supplier'))

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    token=settings.TELEGRAM_BOT_TOKEN
    if not token or token=='YOUR_BOT_TOKEN_HERE':
        print("❌ Set TELEGRAM_BOT_TOKEN in .env"); return

    async def run():
        app=Application.builder().token(token).build()
        MF=MENU_FILTER

        link_conv=ConversationHandler(
            entry_points=[CommandHandler('link',link_start)],
            states={LINK_USER:[MessageHandler(filters.TEXT&~filters.COMMAND,link_user)],
                    LINK_PASS:[MessageHandler(filters.TEXT&~filters.COMMAND,link_pass)]},
            fallbacks=[CommandHandler('cancel',cancel),MessageHandler(MF,menu_interrupt)])

        add_conv=ConversationHandler(
            entry_points=[MessageHandler(filters.Regex('^➕ Add Product$'),sup_add_start),CommandHandler('addproduct',sup_add_start)],
            states={ADD_NAME:[MessageHandler(filters.TEXT&~filters.COMMAND,add_name)],
                    ADD_CAT:[MessageHandler(filters.TEXT&~filters.COMMAND,add_cat)],
                    ADD_STOCK:[MessageHandler(filters.TEXT&~filters.COMMAND,add_stock)],
                    ADD_UNIT:[MessageHandler(filters.TEXT&~filters.COMMAND,add_unit)],
                    ADD_PRICE:[MessageHandler(filters.TEXT&~filters.COMMAND,add_price)],
                    ADD_PACKS:[MessageHandler(filters.TEXT&~filters.COMMAND,add_packs)]},
            fallbacks=[CommandHandler('cancel',cancel),MessageHandler(MF,menu_interrupt)])

        edit_conv=ConversationHandler(
            entry_points=[MessageHandler(filters.Regex('^💰 Edit Price$'),sup_edit_start),CommandHandler('editprice',sup_edit_start)],
            states={EDIT_SEL:[MessageHandler(filters.TEXT&~filters.COMMAND,edit_sel)],
                    EDIT_VAL:[MessageHandler(filters.TEXT&~filters.COMMAND,edit_val)]},
            fallbacks=[CommandHandler('cancel',cancel),MessageHandler(MF,menu_interrupt)])

        stock_conv=ConversationHandler(
            entry_points=[MessageHandler(filters.Regex('^📊 Update Stock$'),sup_stock_start),CommandHandler('stock',sup_stock_start)],
            states={STOCK_SEL:[MessageHandler(filters.TEXT&~filters.COMMAND,stock_sel)],
                    STOCK_VAL:[MessageHandler(filters.TEXT&~filters.COMMAND,stock_val)]},
            fallbacks=[CommandHandler('cancel',cancel),MessageHandler(MF,menu_interrupt)])

        dist_upd_conv=ConversationHandler(
            entry_points=[MessageHandler(filters.Regex('^🚚 Update Delivery$'),dist_update_start)],
            states={DIST_ORDER_SEL:[MessageHandler(filters.TEXT&~filters.COMMAND,dist_order_sel)],
                    DIST_STATUS_SEL:[MessageHandler(filters.TEXT&~filters.COMMAND,dist_status_sel)]},
            fallbacks=[CommandHandler('cancel',cancel),MessageHandler(MF,menu_interrupt)])

        reward_conv=ConversationHandler(
            entry_points=[MessageHandler(filters.Regex('^🎁 Give Rewards$'),dist_reward_start)],
            states={REWARD_SEL:[MessageHandler(filters.TEXT&~filters.COMMAND,reward_sel)],
                    REWARD_PTS:[MessageHandler(filters.TEXT&~filters.COMMAND,reward_pts)],
                    REWARD_NOTE:[MessageHandler(filters.TEXT&~filters.COMMAND,reward_note)]},
            fallbacks=[CommandHandler('cancel',cancel),MessageHandler(MF,menu_interrupt)])

        for h in [link_conv,add_conv,edit_conv,stock_conv,dist_upd_conv,reward_conv]:
            app.add_handler(h)

        app.add_handler(CommandHandler('start',start))
        app.add_handler(CommandHandler('unlink',unlink))
        app.add_handler(CommandHandler('help',help_cmd))
        app.add_handler(CommandHandler('products',sup_products))
        app.add_handler(CommandHandler('orders',sup_orders))
        app.add_handler(CommandHandler('earnings',sup_earnings))
        app.add_handler(MessageHandler(filters.TEXT&~filters.COMMAND,route))

        print("🤖 LaKrish Mart Bot — t.me/Lakrish_Bot")
        print("   Roles: Supplier | Distributor | Customer")
        print("   Ctrl+C to stop\n")

        async with app:
            await app.start()
            await app.updater.start_polling(allowed_updates=Update.ALL_TYPES,drop_pending_updates=True)
            stop=asyncio.Event()
            try: await stop.wait()
            except (KeyboardInterrupt,SystemExit): pass
            await app.updater.stop()
            await app.stop()

    try: asyncio.run(run())
    except KeyboardInterrupt: print("\n👋 Bot stopped.")

if __name__=='__main__':
    main()

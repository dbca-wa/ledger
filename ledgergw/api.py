from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from ledger.accounts import models
from django.contrib.auth.models import Group
from ledgergw import models as ledgergw_models
from ledgergw import reports
from ledger.api import models as ledgerapi_models
from ledger.api import utils as ledgerapi_utils
from ledgergw.utils import get_hpp_payment_link
#from ledgergw import common
from django.db.models import Q
from ledger.checkout import utils
from ledger.payments import utils as payments_utils
from ledger.payments.invoice import utils as utils_ledger_payment_invoice
#from oscar.apps.order.models import Order
from ledger.order.models import Order
from ledger.payments.invoice.models import Invoice, OracleInvoiceDocument, UnpaidInvoice
from ledger.payments import models as payment_models
from ledger.payments.bpoint import models as payment_bpoint_models
from ledger.basket import models as basket_models
from ledger.order import models as order_models
from django.core.files.base import ContentFile
from django.utils.crypto import get_random_string
from django.core import signing
from ledger.payments.models import BpointToken
from ledger.payments.bpoint.facade import Facade
from rest_framework.response import Response
from rest_framework import viewsets, serializers, status, generics, views
from rest_framework.renderers import JSONRenderer
from decimal import Decimal
from ledgergw.serialisers import ReportSerializer, SettlementReportSerializer, OracleSerializer,ItemisedSettlementReportSerializer
from ledgergw import utils as ledgergw_utils
from ledgergw.emails import send_save_payment_method_link_email, send_payment_link_email
from django.http import HttpResponse
from wsgiref.util import FileWrapper
from django.core.exceptions import ValidationError
from datetime import datetime, timedelta
from django.conf import settings
from ledger.payment import forms as payment_forms
from ledger.payments.bpoint.gateway import Gateway
from ledger.basket.middleware import BasketMiddleware
from ledger.address.models import Country
from django.db.models import Q, Max
from ledger.accounts.models import PrivateDocument
import base64
import traceback
import json
import ipaddress
import re
import mimetypes
import requests 
from django.core.cache import cache
from oscar.core.loading import get_class

from oscar.apps.checkout.mixins import OrderPlacementMixin
from oscar.apps.shipping.methods import NoShippingRequired
from oscar.apps.checkout.calculators import OrderTotalCalculator
from ledger.checkout.utils import CheckoutSessionData, create_basket_session_v2
from ledger.payments.facade import invoice_facade
from ledger.payments.utils import systemid_check, LinkedInvoiceCreate
from ledger.payments import helpers
from ledger.basket.models import Basket
from django.core.signing import Signer

#from oscar.core.loading import get_model
#Bankcard = get_model('payment','Bankcard')

import logging
logger = logging.getLogger(__name__)

@csrf_exempt
def user_info_search(request, apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:

            keyword = request.POST.get('keyword', '')
            jsondata = {'status': 200, 'message': 'No Results'}
            jsondata['users'] = [] 
            ledger_user_json = {}
            search_filter = Q()
            query_str_split = keyword.split(" ")
            search_filter |= Q(email__icontains=keyword.lower())
        
            #search_filter |= Q(first_name__icontains=query_str_split[0].lower())
            if len(query_str_split) == 1:
                  search_filter |= Q(first_name__icontains=query_str_split[0].lower())
            if len(query_str_split) > 1:
                  search_filter |= Q(Q(first_name__icontains=query_str_split[0].lower()) & Q(last_name__icontains=query_str_split[1].lower()))
            #for se_wo in query_str_split:
            #     
            #     search_filter |= Q(first_name__icontains=se_wo.lower()) | Q(last_name__icontains=se_wo.lower())

            ledger_users = models.EmailUser.objects.filter(search_filter)[:20]
            #,last_name__icontains=keyword)
            for ledger_obj in ledger_users:

                    ledger_user_json = {}
                    #if keyword.lower() in ledger_obj.first_name.lower()+' '+ledger_obj.last_name.lower() or keyword.lower() in ledger_obj.email.lower():
                    ledger_user_json['ledgerid'] = ledger_obj.id
                    ledger_user_json['email'] = ledger_obj.email
                    ledger_user_json['first_name'] = ledger_obj.first_name
                    ledger_user_json['last_name'] = ledger_obj.last_name
                    ledger_user_json['is_staff'] = ledger_obj.is_staff
                    ledger_user_json['is_superuser'] = ledger_obj.is_superuser
                    ledger_user_json['is_active'] = ledger_obj.is_active
                    ledger_user_json['date_joined'] = ledger_obj.date_joined.strftime('%d/%m/%Y %H:%M')
                    ledger_user_json['title'] = ledger_obj.title
                    if ledger_obj.dob:
                        ledger_user_json['dob'] = ledger_obj.dob.strftime('%d/%m/%Y %H:%M')
                    else:
                        ledger_user_json['dob'] = None
                    ledger_user_json['phone_number'] = ledger_obj.phone_number
                    ledger_user_json['position_title'] = ledger_obj.position_title
                    ledger_user_json['mobile_number'] = ledger_obj.mobile_number
                    ledger_user_json['fax_number'] = ledger_obj.fax_number
                    ledger_user_json['organisation'] = ledger_obj.organisation
                    #ledger_user_json['identification'] = ledger_obj.identification
                    #ledger_user_json['senior_card'] = ledger_obj.senior_card
                    ledger_user_json['character_flagged'] = ledger_obj.character_flagged
                    ledger_user_json['character_comments'] = ledger_obj.character_comments
                    ledger_user_json['extra_data'] = ledger_obj.extra_data
                    ledger_user_json['fullname'] = ledger_obj.get_full_name()
                    if ledger_obj.dob:
                        ledger_user_json['fullnamedob'] = ledger_obj.get_full_name_dob()
                    else:
                        ledger_user_json['fullnamedob'] = None
                    # Groups
                    #ledger_user_group = []
                    #for g in ledger_obj.groups.all():
                    #    ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                    #ledger_user_json['groups'] = ledger_user_group

                    jsondata['users'].append(ledger_user_json)
                    jsondata['status'] = 200
                    jsondata['message'] = 'Results'

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    return HttpResponse(json.dumps(jsondata), content_type='application/json')

@csrf_exempt
def update_user_info_id(request, userid,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    
    post_list = list(request.POST)
    
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        api_key_obj = ledgerapi_models.API.objects.filter(api_key=apikey,active=1)
        api_key_obj_update_key = "{} ({}) ".format(api_key_obj[0].system_id,api_key_obj[0].id)
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ledger_user = models.EmailUser.objects.filter(id=int(userid))

            if ledger_user.count() > 0:
                #ledger_obj = ledger_user[0]
                jsondata['status'] = 200
                jsondata['message'] = 'User updated'
                ledger_obj = models.EmailUser.objects.get(id=int(userid))
                
                # Get authenticated user
                ledger_changeuser_obj = None
                if 'authenticated_ledger_id' in post_list:
                   ledger_changeuser_obj = models.EmailUser.objects.get(id=int(request.POST.get('authenticated_ledger_id')))

                residential_address_obj = {}
                postal_address_obj = {}
                if 'residential_address' in post_list:
                    residential_address_obj = json.loads(request.POST.get('residential_address'))
                if 'postal_address' in post_list:
                    postal_address_obj = json.loads(request.POST.get('postal_address'))
                if 'identification' in post_list:
                    identification_obj = json.loads(request.POST.get('identification'))
                    extension = ''
                    if identification_obj['filename'][-4:-3] == '.':
                        extension = identification_obj['filename'][-4:]
                    if identification_obj['filename'][-5:-4] == '.':
                        extension = identification_obj['filename'][-5:]

                    randomfile_name = get_random_string(length=5, allowed_chars=u'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
                    b64data = identification_obj['base64'].split(",")
                    cfile = ContentFile(base64.b64decode(b64data[1]), name=randomfile_name+'-'+identification_obj['filename'])
                    doc = PrivateDocument()
                    doc.upload = cfile
                    doc.name = identification_obj['filename']
                    doc.file_group = int(1)
                    doc.file_group_ref_id =int(ledger_obj.id)
                    doc.extension = extension
                    doc.save()
                    ledger_obj.identification2 = doc
                    ledger_obj.save()
                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="identification2", change_value="ledger_api_client_"+api_key_obj_update_key+": " +identification_obj['filename'],change_by=ledger_changeuser_obj)

                if 'dob' in post_list:
                    dob = request.POST.get('dob')
                    dob = ledgergw_utils.remove_html_tags(dob)
                    date_dob = datetime.strptime(dob, '%d/%m/%Y').date()
                    
                    if ledger_obj.dob != date_dob:                            
                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="dob", change_value="ledger_api_client_"+api_key_obj_update_key+": " +dob,change_by=ledger_changeuser_obj)

                    ledger_obj.dob = date_dob
                if 'residential_address' in post_list:
                    print (residential_address_obj)
                    print (ledger_obj.residential_address)
                    if ledger_obj.residential_address is None:
                        if Country.objects.filter(iso_3166_1_a2=residential_address_obj['residential_country']).count() > 0:
                            pass 
                        else:
                            residential_address_obj['residential_country'] = "AU"                           
                        
                        
                        residential_address =  models.Address.objects.create(user=ledger_obj,
                                                  line1=ledgergw_utils.remove_html_tags(residential_address_obj['residential_line1']),
                                                  locality=ledgergw_utils.remove_html_tags(residential_address_obj['residential_locality']),
                                                  state=ledgergw_utils.remove_html_tags(residential_address_obj['residential_state']),
                                                  postcode=ledgergw_utils.remove_html_tags(residential_address_obj['residential_postcode']),
                                                  country=ledgergw_utils.remove_html_tags(residential_address_obj['residential_country']),
                                                 )
                        
                        
                            
                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_line1", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_line1']),change_by=ledger_changeuser_obj)
                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_locality", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_locality']),change_by=ledger_changeuser_obj)
                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_state", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_state']),change_by=ledger_changeuser_obj)
                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_postcode", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_postcode']),change_by=ledger_changeuser_obj)
                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_country", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_country']),change_by=ledger_changeuser_obj)                            

                        ledger_obj.residential_address = residential_address
                    else:   
               
                        if 'residential_line1' in residential_address_obj:
                                print (residential_address_obj)
                                if ledger_obj.residential_address.line1 != residential_address_obj['residential_line1']:                                        
                                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_line1", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_line1']),change_by=ledger_changeuser_obj)                               
                                ledger_obj.residential_address.line1 =ledgergw_utils.remove_html_tags(residential_address_obj['residential_line1'])
                        if 'residential_locality' in residential_address_obj:
                                                                                                
                                if ledger_obj.residential_address.locality != residential_address_obj['residential_locality']: 
                                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_locality", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_locality']),change_by=ledger_changeuser_obj)                                
                                ledger_obj.residential_address.locality = ledgergw_utils.remove_html_tags(residential_address_obj['residential_locality'])
                        if 'residential_state' in residential_address_obj:                                
                                if ledger_obj.residential_address.state != residential_address_obj['residential_state']: 
                                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_state", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_state']),change_by=ledger_changeuser_obj)    
                                ledger_obj.residential_address.state = ledgergw_utils.remove_html_tags(residential_address_obj['residential_state'])
                        if 'residential_postcode' in residential_address_obj:                                   
                                if ledger_obj.residential_address.postcode != residential_address_obj['residential_postcode']: 
                                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_postcode", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_postcode']),change_by=ledger_changeuser_obj) 
                                ledger_obj.residential_address.postcode = ledgergw_utils.remove_html_tags(residential_address_obj['residential_postcode'])                                 
                        if 'residential_country' in residential_address_obj:                                
                                if ledger_obj.residential_address.country != residential_address_obj['residential_country']: 
                                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="residential_country", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(residential_address_obj['residential_country']),change_by=ledger_changeuser_obj) 
                                ledger_obj.residential_address.country = ledgergw_utils.remove_html_tags(residential_address_obj['residential_country'])                                
                        
                        ledger_obj.residential_address.save()
                if 'postal_address' in post_list: 
                    if ledger_obj.postal_address is None:
   
                        try:                             
                            if Country.objects.filter(iso_3166_1_a2=postal_address_obj['postal_country']).count() > 0:
                                pass 
                            else:
                                postal_address_obj['postal_country'] = "AU"                                    
                            
                            postal_address =  models.Address.objects.create(user=ledger_obj,
                                                  line1=ledgergw_utils.remove_html_tags(postal_address_obj['postal_line1']),
                                                  locality=ledgergw_utils.remove_html_tags(postal_address_obj['postal_locality']),
                                                  state=ledgergw_utils.remove_html_tags(postal_address_obj['postal_state']),
                                                  postcode=ledgergw_utils.remove_html_tags(postal_address_obj['postal_postcode']),
                                                  country=ledgergw_utils.remove_html_tags(postal_address_obj['postal_country']),
                                                 )                            
                            ledger_obj.postal_address = postal_address                            
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_line1", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_line1']),change_by=ledger_changeuser_obj)                            
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_locality", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_locality']),change_by=ledger_changeuser_obj)                            
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_state", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_state']),change_by=ledger_changeuser_obj)                            
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_postcode", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_postcode']),change_by=ledger_changeuser_obj)                            
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_country", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_country']),change_by=ledger_changeuser_obj)                                                     

                            if 'postal_same_as_residential' in postal_address_obj:                                    
                                    if ledger_obj.postal_same_as_residential != postal_address_obj['postal_same_as_residential']: 
                                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_same_as_residential", change_value="ledger_api_client_"+api_key_obj_update_key+": " +str(postal_address_obj['postal_same_as_residential']),change_by=ledger_changeuser_obj)                                   
                                    if isinstance(postal_address_obj['postal_same_as_residential'], bool):
                                        ledger_obj.postal_same_as_residential = postal_address_obj['postal_same_as_residential']                            
                        except Exception as e:
                            print (str(e))
                            jsondata['status'] = '404'
                            jsondata['message'] = 'unable to create postal address'
                        
                        
                    else:
                        try: 
                            if 'postal_line1' in postal_address_obj:

                                if ledger_obj.postal_address.line1 != postal_address_obj['postal_line1']: 
                                    models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_line1", change_value="ledger_api_client_"+api_key_obj_update_key+": "+ledgergw_utils.remove_html_tags(postal_address_obj['postal_line1']),change_by=ledger_changeuser_obj) 
                                ledger_obj.postal_address.line1 = ledgergw_utils.remove_html_tags(postal_address_obj['postal_line1'])
                            if 'postal_locality' in postal_address_obj:

                                    if ledger_obj.postal_address.locality != postal_address_obj['postal_locality']: 
                                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_locality", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_locality']),change_by=ledger_changeuser_obj)                                
                                    ledger_obj.postal_address.locality = ledgergw_utils.remove_html_tags(postal_address_obj['postal_locality'])
                            if 'postal_state' in postal_address_obj:

                                    if ledger_obj.postal_address.state != postal_address_obj['postal_state']: 
                                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_state", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_state']),change_by=ledger_changeuser_obj)                                  
                                    ledger_obj.postal_address.state = ledgergw_utils.remove_html_tags(postal_address_obj['postal_state'])
                            if 'postal_postcode' in postal_address_obj:

                                    if ledger_obj.postal_address.postcode != postal_address_obj['postal_postcode']: 
                                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_postcode", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_postcode']),change_by=ledger_changeuser_obj)                                  
                                    ledger_obj.postal_address.postcode = ledgergw_utils.remove_html_tags(postal_address_obj['postal_postcode'])
                            if 'postal_country' in postal_address_obj:
                                    if ledger_obj.postal_address.country != postal_address_obj['postal_country']: 
                                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_country", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(postal_address_obj['postal_country']),change_by=ledger_changeuser_obj)                                   
                                    ledger_obj.postal_address.country = ledgergw_utils.remove_html_tags(postal_address_obj['postal_country'])

                            if 'postal_same_as_residential' in postal_address_obj:                                    
                                    if ledger_obj.postal_same_as_residential != postal_address_obj['postal_same_as_residential']: 
                                        models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="postal_same_as_residential", change_value="ledger_api_client_"+api_key_obj_update_key+": " +str(postal_address_obj['postal_same_as_residential']),change_by=ledger_changeuser_obj)                                   
                                    if isinstance(postal_address_obj['postal_same_as_residential'], bool):
                                        ledger_obj.postal_same_as_residential = postal_address_obj['postal_same_as_residential']

                            ledger_obj.postal_address.save()
                        except Exception as e:
                            print (str(e))
                            jsondata['status'] = '404'
                            jsondata['message'] = 'unable to update postal address'                            
                try:
                    if 'phone_number' in post_list:
                        
                        phone_number = request.POST.get('phone_number')
                        if ledger_obj.phone_number != phone_number: 
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="phone_number", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(str(phone_number)),change_by=ledger_changeuser_obj)                                   
                                    
                        ledger_obj.phone_number = ledgergw_utils.remove_html_tags(request.POST.get('phone_number'))
                    
                    if 'mobile_number' in post_list:
                        mobile_number = request.POST.get('mobile_number')
                        if ledger_obj.mobile_number != mobile_number: 
                            models.EmailUserChangeLog.objects.create(emailuser=ledger_user[0], change_key="mobile_number", change_value="ledger_api_client_"+api_key_obj_update_key+": " +ledgergw_utils.remove_html_tags(str(mobile_number)),change_by=ledger_changeuser_obj)                        
                        ledger_obj.mobile_number = ledgergw_utils.remove_html_tags(request.POST.get('mobile_number'))
                except Exception as e:
                    print (str(e))
                    jsondata['status'] = '404'
                    jsondata['message'] = 'unable to updating contact information'                   
                ledger_obj.save()
                #jsondata['user'] = ledger_user_json
                # jsondata['status'] = 200
                # jsondata['message'] = 'User updated'
            else:
                jsondata['status'] = '404'
                jsondata['message'] = 'User not found'
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    return HttpResponse(json.dumps(jsondata), content_type='application/json')

@csrf_exempt
def user_info_id(request, userid,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:

            ledger_user = models.EmailUser.objects.filter(id=int(userid))
            if ledger_user.count() > 0:
                    ledger_obj = ledger_user[0]
                    ledger_user_json['ledgerid'] = ledger_obj.id
                    ledger_user_json['email'] = ledger_obj.email
                    ledger_user_json['first_name'] = ledger_obj.first_name
                    ledger_user_json['last_name'] = ledger_obj.last_name
                    ledger_user_json['legal_first_name'] = ledger_obj.legal_first_name
                    ledger_user_json['legal_last_name'] = ledger_obj.legal_last_name                    
                    ledger_user_json['is_staff'] = ledger_obj.is_staff
                    ledger_user_json['is_superuser'] = ledger_obj.is_superuser
                    ledger_user_json['is_active'] = ledger_obj.is_active
                    ledger_user_json['date_joined'] = ledger_obj.date_joined.strftime('%d/%m/%Y %H:%M')
                    ledger_user_json['title'] = ledger_obj.title
                    if ledger_obj.dob:
                        ledger_user_json['dob'] = ledger_obj.dob.strftime('%d/%m/%Y')
                    else:
                        ledger_user_json['legal_dob'] = None
                    if ledger_obj.legal_dob:
                        ledger_user_json['legal_dob'] = ledger_obj.legal_dob.strftime('%d/%m/%Y')
                    else:
                        ledger_user_json['legal_dob'] = None                        

                        
                    ledger_user_json['phone_number'] = ledger_obj.phone_number
                    ledger_user_json['position_title'] = ledger_obj.position_title
                    ledger_user_json['mobile_number'] = ledger_obj.mobile_number
                    ledger_user_json['fax_number'] = ledger_obj.fax_number
                    ledger_user_json['organisation'] = ledger_obj.organisation
                    identification2 = ''
                    if ledger_obj.identification2:
                        identification2 = ledger_obj.identification2.name

                    ledger_user_json['identification']  = identification2
                    #ledger_user_json['identification'] = ledger_obj.identification
                    #ledger_user_json['senior_card'] = ledger_obj.senior_card
                    ledger_user_json['character_flagged'] = ledger_obj.character_flagged
                    ledger_user_json['character_comments'] = ledger_obj.character_comments
                    ledger_user_json['extra_data'] = ledger_obj.extra_data
                    ledger_user_json['fullname'] = ledger_obj.get_full_name()
                    if ledger_obj.dob:
                        ledger_user_json['fullnamedob'] = ledger_obj.get_full_name_dob()
                    else:
                        ledger_user_json['fullnamedob'] = None
                        
                    
                    ledger_user_json['residential_address'] =  {}
                    ledger_user_json['residential_address']['line1'] = ""
                    ledger_user_json['residential_address']['line2'] = ""
                    ledger_user_json['residential_address']['line3'] = ""
                    ledger_user_json['residential_address']['locality'] = ""
                    ledger_user_json['residential_address']['state'] = ""
                    ledger_user_json['residential_address']['country'] = ""
                    ledger_user_json['residential_address']['postcode'] = ""
                    
                    if ledger_obj.residential_address:
                         ledger_user_json['residential_address']['line1'] = ledger_obj.residential_address.line1
                         ledger_user_json['residential_address']['line2'] = ledger_obj.residential_address.line2
                         ledger_user_json['residential_address']['line3'] = ledger_obj.residential_address.line3
                         ledger_user_json['residential_address']['locality'] = ledger_obj.residential_address.locality
                         ledger_user_json['residential_address']['state'] = ledger_obj.residential_address.state
                         if ledger_obj.residential_address.country:
                             ledger_user_json['residential_address']['country'] = ledger_obj.residential_address.country.code
                         ledger_user_json['residential_address']['postcode'] = ledger_obj.residential_address.postcode

                    ledger_user_json['postal_address'] = {}
                    ledger_user_json['postal_address']['line1'] = ""
                    ledger_user_json['postal_address']['line2'] = ""
                    ledger_user_json['postal_address']['line3'] = ""
                    ledger_user_json['postal_address']['locality'] = ""
                    ledger_user_json['postal_address']['state'] = ""
                    ledger_user_json['postal_address']['country'] = ""
                    ledger_user_json['postal_address']['postcode'] = ""

                    if ledger_obj.postal_address:
                         ledger_user_json['postal_address']['line1'] = ledger_obj.postal_address.line1
                         ledger_user_json['postal_address']['line2'] = ledger_obj.postal_address.line2
                         ledger_user_json['postal_address']['line3'] = ledger_obj.postal_address.line3
                         ledger_user_json['postal_address']['locality'] = ledger_obj.postal_address.locality
                         ledger_user_json['postal_address']['state'] = ledger_obj.postal_address.state
                         ledger_user_json['postal_address']['country'] = ""
                         if ledger_obj.postal_address.country:
                             ledger_user_json['postal_address']['country'] = ledger_obj.postal_address.country.code
                         ledger_user_json['postal_address']['postcode'] = ledger_obj.postal_address.postcode
                    ledger_user_json['postal_same_as_residential'] = ledger_obj.postal_same_as_residential

                    # Groups
                    ledger_user_group = []
                    for g in ledger_obj.groups.all():
                        ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                    ledger_user_json['groups'] = ledger_user_group                    
                    jsondata['information_status'] = {"personal_details_completed" : False,
                                                              "address_details_completed": False,
                                                              "contact_details_completed": False,    
                                                              "identification_details_completed" : False                                                       
                                                             }
                    
                    # if len(ledger_user_json['dob']) == 10:
                    #     jsondata['information_status']["personal_details_completed"] = True
                        
                    jsondata['user'] = ledger_user_json
                    jsondata['status'] = 200
                    jsondata['message'] = 'User Found'
            else:
                jsondata['status'] = '404'
                jsondata['message'] = 'User not found'
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    return HttpResponse(json.dumps(jsondata), content_type='application/json')


@csrf_exempt
def user_info(request, ledgeremail,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ledgeremail=ledgeremail.lower()
            ledgeremail=ledgeremail.replace(" ","")
            ledger_user = models.EmailUser.objects.filter(email=ledgeremail)
            # Post Variable
            first_name = request.POST.get('first_name','')
            last_name =  request.POST.get('last_name','')

            if ledger_user.count() == 0:
                 a = models.EmailUser.objects.create(email=ledgeremail,first_name=first_name,last_name=last_name)
                 #a.save()
                 #ledger_user = models.EmailUser.objects.filter(email=ledgeremail)
                 #ledger_user.save()
            if ledger_user.count() > 0:
                 pass
                 ledger_user_obj = models.EmailUser.objects.get(id=ledger_user[0].id)
                 ledger_user_obj.first_name = first_name
                 ledger_user_obj.last_name = last_name
                 ledger_user_obj.save()
                 ledger_user = models.EmailUser.objects.filter(email=ledgeremail)

            if ledger_user.count() > 0:
                    ledger_obj = ledger_user[0]
                    ledger_user_json['ledgerid'] = ledger_obj.id
                    ledger_user_json['email'] = ledger_obj.email
                    ledger_user_json['first_name'] = ledger_obj.first_name
                    ledger_user_json['last_name'] = ledger_obj.last_name
                    ledger_user_json['is_staff'] = ledger_obj.is_staff
                    ledger_user_json['is_superuser'] = ledger_obj.is_superuser
                    ledger_user_json['is_active'] = ledger_obj.is_active
                    ledger_user_json['date_joined'] = ledger_obj.date_joined.strftime('%d/%m/%Y %H:%M')
                    ledger_user_json['title'] = ledger_obj.title
                    if ledger_obj.dob:
                        ledger_user_json['dob'] = ledger_obj.dob.strftime('%d/%m/%Y %H:%M')
                    else:
                        ledger_user_json['dob'] = None
                    ledger_user_json['phone_number'] = ledger_obj.phone_number
                    ledger_user_json['position_title'] = ledger_obj.position_title
                    ledger_user_json['mobile_number'] = ledger_obj.mobile_number
                    ledger_user_json['fax_number'] = ledger_obj.fax_number
                    ledger_user_json['organisation'] = ledger_obj.organisation
                    #ledger_user_json['residential_address'] =  {}
                    #if ledger_obj.residential_address:
                    #     ledger_user_json['residential_address']['line1'] = ledger_obj.residential_address.line1 

                    #ledger_user_json['residential_address'] = ledger_obj.residential_address
                    #ledger_user_json['postal_address'] = ledger_obj.postal_address
                    #ledger_user_json['billing_address'] = ledger_obj.billing_address
                    #ledger_user_json['identification'] = ledger_obj.identification
                    #ledger_user_json['senior_card'] = ledger_obj.senior_card
                    ledger_user_json['character_flagged'] = ledger_obj.character_flagged
                    ledger_user_json['character_comments'] = ledger_obj.character_comments
                    ledger_user_json['extra_data'] = ledger_obj.extra_data
                    ledger_user_json['fullname'] = ledger_obj.get_full_name()
                    if ledger_obj.dob:
                        ledger_user_json['fullnamedob'] = ledger_obj.get_full_name_dob()
                    else:
                        ledger_user_json['fullnamedob'] = None
                    # Groups
                    ledger_user_group = []
                    for g in ledger_obj.groups.all():
                        ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                    ledger_user_json['groups'] = ledger_user_group
                    jsondata['user'] = ledger_user_json
                    jsondata['status'] = 200
                    jsondata['message'] = 'User Found'
            else:
                jsondata['status'] = '404'
                jsondata['message'] = 'User not found'
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    return HttpResponse(json.dumps(jsondata), content_type='application/json')



@csrf_exempt
def user_group_info(request, ledger_id,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    query_exists = False
    ledger_user_json  = {}
    filter_post = json.loads(request.POST['filter'])
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ledger_user = models.EmailUser.objects.filter(id=ledger_id)
            if ledger_user.count() > 0:
                    ledger_obj = ledger_user[0]
                    ledger_user_group = []
                    if len(filter_post) > 0: 
                        if 'name' in filter_post:
                            query = ledger_obj.groups.filter(name=filter_post['name'])
                            for g in query:
                                  ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                        if 'id' in filter_post:
                            query = ledger_obj.groups.filter(id=int(filter_post['id']))
                            for g in query:
                                ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                        if 'name' in filter_post and 'id' in filter_post:
                            query = ledger_obj.groups.filter(name=filter_post['name'], id=int(filter_post['id']))
                            for g in query:
                                ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                        query_exists = query.exists()

                    else:
                        for g in ledger_obj.groups.all():
                             ledger_user_group.append({'group_id': g.id, 'group_name': g.name})
                    ledger_user_json['groups'] = ledger_user_group
                    jsondata['groups'] = ledger_user_json
                    jsondata['query_exists'] = query_exists
                    jsondata['status'] = 200
                    jsondata['message'] = 'User Found'
            else:
                jsondata['status'] = '404'
                jsondata['message'] = 'User not found'
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    return HttpResponse(json.dumps(jsondata), content_type='application/json')


def group_info(request, apikey):
    ledger_json  = {}
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            groups = Group.objects.all()
            ledger_json['groups_list'] = []
            ledger_json['groups_id_map'] = {}
            ledger_json['groups_name_map'] = {}
            for g in groups:
                ledger_json['groups_list'].append({'group_id': g.id,'group_name': g.name})
                ledger_json['groups_id_map'][g.id] = g.name
                ledger_json['groups_name_map'][g.name] = g.id

            jsondata['groups_list'] = ledger_json['groups_list']
            jsondata['groups_id_map'] = ledger_json['groups_id_map']
            jsondata['groups_name_map'] = ledger_json['groups_name_map']

            jsondata['status'] = 200
            jsondata['message'] = 'Groups Retreived'

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'

    return HttpResponse(json.dumps(jsondata), content_type='application/json')


@csrf_exempt
def add_update_file_emailuser(request, apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            emailuser_id = request.POST.get('emailuser_id', '')
            file_group_id = request.POST.get('file_group_id', None)
            filebase64 = request.POST['filebase64']
            extension = request.POST.get('extension',None)

            randomfile_name = get_random_string(length=15, allowed_chars=u'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
            b64data = filebase64.split(",") 
            cfile = ContentFile(base64.b64decode(b64data[1]), name=randomfile_name+'.'+extension)
            private_document = models.PrivateDocument.objects.create(upload=cfile,name=randomfile_name,file_group=file_group_id,file_group_ref_id=emailuser_id,extension=extension)
            email_user = models.EmailUser.objects.get(id=emailuser_id)
            if int(file_group_id) == 1:
               email_user.identification2=private_document
               email_user.save()
            if int(file_group_id) == 2:
               email_user.senior_card2=private_document
               email_user.save()
            
            jsondata = {'status': 200, 'message': 'Results',}
        else:
           jsondata['status'] = 403
           jsondata['message'] = 'Access Forbidden'

    return HttpResponse(json.dumps(jsondata), content_type='application/json')

@csrf_exempt
def get_private_document(request, apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            private_document_id = request.POST.get('private_document_id', None)
            private_document = models.PrivateDocument.objects.get(id=private_document_id)

            #print (private_document.upload.path)
            with open(private_document.upload.path, "rb") as doc:
                 encoded_doc = base64.b64encode(doc.read())
            #print (encoded_doc)
            jsondata = {'status': 200, 'message': 'Results','data': encoded_doc.decode(), 'filename': private_document.name, 'extension': private_document.extension}
        else:
           jsondata['status'] = 403
           jsondata['message'] = 'Access Forbidden'

    return HttpResponse(json.dumps(jsondata), content_type='application/json')



@csrf_exempt
def create_basket_session(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    print ("create_basket_session")
    print (request.COOKIES)
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            print ("API create_basket_session")
            parameters = json.loads(request.POST.get('parameters', "{}"))
            emailuser_id = request.POST.get('emailuser_id', None)
            try: 
                 basket, basket_hash = utils.create_basket_session_v2(emailuser_id,parameters)

                 print ("BASKET CREATED")
                 print (basket)
                 jsondata['status'] = 200
                 jsondata['message'] = 'Success'
                 jsondata['data'] = {'basket_hash': basket_hash}
            except:
                 jsondata['status'] = 500
                 jsondata['message'] = 'Error creating payment basket'
                 jsondata['data'] = {}
            #ledger_user = models.EmailUser.objects.filter(email=ledgeremail)
            #if ledger_user.count() == 0:

            #     a = models.EmailUser.objects.create(email=ledgeremail,first_name=request.POST['first_name'],last_name=request.POST['last_name'])
            #     ledger_user = models.EmailUser.objects.filter(email=ledgeremail)
            #     ledger_user.save()
            #else:
            #    jsondata['status'] = '404'
            #    jsondata['message'] = 'User not found'
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    return HttpResponse(json.dumps(jsondata), content_type='application/json')


@csrf_exempt
def create_checkout_session(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            print ("API create_basket_session")
            checkout_parameters = json.loads(request.POST.get('checkout_parameters', "{}"))
            resp = utils.create_checkout_session(request,checkout_parameters)
            jsondata['status'] = 200
            jsondata['message'] = 'Success'
            jsondata['data'] = {}
            #jsondata['data'] = {'basket_hash': basket_hash}

            #ledger_user = models.EmailUser.objects.filter(email=ledgeremail)
            #if ledger_user.count() == 0:

            #     a = models.EmailUser.objects.create(email=ledgeremail,first_name=request.POST['first_name'],last_name=request.POST['last_name'])
            #     ledger_user = models.EmailUser.objects.filter(email=ledgeremail)
            #     ledger_user.save()
            #else:
            #    jsondata['status'] = '404'
            #    jsondata['message'] = 'User not found'
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    response.set_cookie('CookieTest', 'Testing',5)
    return response

@csrf_exempt
def get_order_info(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            print ("API get_order_info")
            data = json.loads(request.POST.get('data', "{}"))
            if 'basket_id' in data:
               order = Order.objects.get(basket__id=data['basket_id'])
            if 'number' in data:
               order = Order.objects.get(number=data['number'])

            order_obj = {}
            order_obj['id'] = order.id
            order_obj['number'] = order.number
            #order_obj['owner'] = order.owner
            order_obj['user_id'] = None
            if order.user:
                 order_obj['user_id'] = order.user.id

            jsondata['status'] = 200
            jsondata['message'] = 'Success'
            jsondata['data'] = {'order': order_obj}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    response.set_cookie('CookieTest', 'Testing',5)
    return response

@csrf_exempt
def get_order_lines(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            print ("API get_order_line")
            data = json.loads(request.POST.get('data', "{}"))
            order = []
            order_obj = []

            if 'number' in data:
                order_info = order_models.Order.objects.filter(number=data['number'])
                if order_info.count() > 0:
                     order = order_models.Line.objects.filter(order=order_info[0])#,oracle_code=data['oracle_code'])

            if 'order_id' in data:
                order = order_models.Line.objects.filter(order_id=data['order_id'])

            for o in order:
               row = {}
               row['id'] = o.id
               row['title'] = o.title
               row['oracle_code'] = o.oracle_code
               row['quantity'] = o.quantity
               row['price_incl_tax'] = str(o.line_price_incl_tax)
               row['price_excl_tax'] = str(o.line_price_excl_tax)
               row['paid'] = str(o.paid)
               row['unit_price_incl_tax'] = str(o.unit_price_incl_tax)
               row['unit_price_excl_tax'] = str(o.unit_price_excl_tax)

               order_obj.append(row)
            jsondata['status'] = 200
            jsondata['message'] = 'Success'
            jsondata['data'] = {'orderlines': order_obj}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    response.set_cookie('CookieTest', 'Testing',5)
    return response

#is = ledger_payments_models.OracleInterfaceSystem.objects.filter(system_id=system_id_zeroed,enabled=True),

def get_failed_refund_totals(request,apikey,system_id):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            total_fr = payment_models.RefundFailed.objects.filter(system_identifier__system_id=system_id, status=0).count()
            jsondata['status'] = 200
            jsondata['message'] = 'Success'
            jsondata['data'] = {'total_failed': total_fr}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    response.set_cookie('CookieTest', 'Testing',5)
    return response

@csrf_exempt
def oracle_interface_system(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            data = json.loads(request.POST.get('data', "{}"))
            ois = payment_models.OracleInterfaceSystem.objects.filter(system_id=system_id_zeroed,enabled=True)
            if ois.count() > 0:
                ois_obj['system_id'] = ois[0].system_id
                ois_obj['system_name'] = ois[0].system_name
                ois_obj['enabled'] = ois[0].enabled
                ois_obj['integration_type'] = ois[0].integration_type

            jsondata['status'] = 200
            jsondata['message'] = 'Success'
            jsondata['data'] = {'ois': ois_obj}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    response.set_cookie('CookieTest', 'Testing',5)
    return response

@csrf_exempt
def get_basket_for_future_invoice(request,apikey, reference):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    print ("get_basket_for_future_invoice")
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            user_logged_in = request.POST.get('user_logged_in',None)
            fallback_url = request.POST.get('fallback_url', None)
            return_url = request.POST.get('return_url', None)
            try:
               pass
               if Invoice.objects.filter(reference=reference).count() > 0:
                        invoice = Invoice.objects.get(reference=reference)
                        if invoice.payment_status == 'unpaid': 
                             order_number = invoice.order_number
                             order_obj = Order.objects.filter(number=order_number)
                             basket_id = None
                             if order_obj.count() > 0:
                                  if order_obj[0].basket:

                                       if order_obj[0].basket.status == 'Open':
                                            basket_models.Basket.objects.filter(id=order_obj[0].basket.id).update(status='Saved')
                                            order_obj[0].basket = "Saved"                                    
                                      
                                       if order_obj[0].basket.status == 'Saved': 
                                            basket_id = order_obj[0].basket.id
                                            basket_middleware = BasketMiddleware(None).get_basket_hash(basket_id) 
                                            jsondata['status'] = 200
                                            jsondata['message'] = 'Success'
                                            jsondata['data'] = {"basket_hash": basket_middleware}
                                            checkout_params = {
                                                  'system': invoice.system,
                                                  'fallback_url': fallback_url,
                                                  'return_url': return_url,
                                                  'return_preload_url': order_obj[0].basket.notification_url,
                                                  'force_redirect': True,
                                                  'proxy': False,
                                                  'session_type' : 'ledger_api',
                                                  'basket_owner' : order_obj[0].basket.owner.id,
                                                  'user_logged_in' : user_logged_in
                                            }
                                            resp = utils.create_checkout_session(request,checkout_params)
                                            session_data = CheckoutSessionData(request)
                                       else:
                                           jsondata['status'] = 400
                                           jsondata['message'] = 'Error: Invalid Order'

                                  else:
                                      jsondata['status'] = 400
                                      jsondata['message'] = 'Error: Invalid Basket'

                             else:
                                 jsondata['status'] = 400
                                 jsondata['message'] = 'Error: Invalid Order'
                        else:
                            jsondata['status'] = 400
                            jsondata['message'] = 'Error: Invoice is not unpaid'
                            
               else:
                   pass

            except Exception as e:
                print (e)
                print ("ERROR")
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    response.set_cookie(settings.SESSION_COOKIE_NAME, request.session.session_key,86400)
    response.set_cookie(settings.OSCAR_BASKET_COOKIE_OPEN, basket_middleware,3600)
    return response




@csrf_exempt
def get_invoice_properties(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    print ("API get_invoice_properties 1") 
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            print ("API get_invoice_properties 2")
            data = json.loads(request.POST.get('data', "{}"))
            print (data)
            if Invoice.objects.filter(id=data['invoice_id']).count() > 0:
                 try:
                       invoice = Invoice.objects.get(id=data['invoice_id'])
                       invoice_obj = {}
                       invoice_obj['id'] = invoice.id
                       invoice_obj['text'] = invoice.text
                       invoice_obj['amount'] = str(invoice.amount)
                       invoice_obj['order_number'] = invoice.order_number
                       invoice_obj['reference'] = invoice.reference
                       invoice_obj['system'] = invoice.system
                       invoice_obj['token'] = invoice.token
                       invoice_obj['voided'] = invoice.voided
                       invoice_obj['previous_invoice'] = invoice.previous_invoice
                       invoice_obj['settlement_date'] = ''
                       if invoice.settlement_date:
                           invoice_obj['settlement_date'] = invoice.settlement_date.strftime('%d/%m/%Y')
                       
                       invoice_obj['payment_method'] = invoice.payment_method
                       invoice_obj['biller_code'] = invoice.biller_code
                       invoice_obj['number'] = invoice.number
                       if invoice.owner:
                           invoice_obj['owner'] = invoice.owner.id
                       else:
                           invoice_obj['owner'] = None
                       invoice_obj['refundable_amount'] = str(invoice.refundable_amount)
                       invoice_obj['refundable'] = invoice.refundable
                       invoice_obj['num_items'] = invoice.num_items
                       #invoice_obj['linked_bpay_transactions'] = invoice.linked_bpay_transactions

                       invoice_obj['payment_amount'] = str(invoice.payment_amount)
                       invoice_obj['total_payment_amount'] = str(invoice.total_payment_amount)
                       invoice_obj['refund_amount'] = str(invoice.refund_amount)
                       invoice_obj['deduction_amount'] = str(invoice.deduction_amount)
                       invoice_obj['transferable_amount'] = str(invoice.transferable_amount)
                       invoice_obj['balance'] = str(invoice.balance)
                       invoice_obj['payment_status'] = invoice.payment_status
                       invoice_obj['oracle_invoice_number'] = invoice.oracle_invoice_number
                       
                       jsondata['status'] = 200
                       jsondata['message'] = 'Success'
                       jsondata['data'] = {'invoice': invoice_obj}
                      
                 except Exception as e:
                       jsondata['status'] = 500
                       jsondata['message'] = 'Invoice Error: '+str(e)                       
                       print ("ERROR")
                       print (e)
            else:
                 jsondata['status'] = 404
                 jsondata['message'] = 'not found'
                 jsondata['data'] = {'invoice': None}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

def get_linked_invoice_data_by_booking_reference(booking_reference, system_id):
    linked_payment_data = {}
    ois = payment_models.OracleInterfaceSystem.objects.get(system_id=system_id)
    li = payment_models.LinkedInvoice.objects.filter(booking_reference=booking_reference,system_identifier=ois)
    if li.count() > 0:
        invoice_group_id = li[0].invoice_group_id
        linked_payment_data = get_linked_invoice_data(invoice_group_id,system_id)
    return linked_payment_data

def get_linked_invoice_data(invoice_group_id, system_id):
    linked_payment_data = {'total_available': '0.00', 'txn_pool': {}}
    invoice_array = []
    total_available = Decimal('0.00')
    ois = payment_models.OracleInterfaceSystem.objects.get(system_id=system_id)
    li = payment_models.LinkedInvoice.objects.filter(invoice_group_id=invoice_group_id,system_identifier=ois)
    for lp in li:
        if lp.invoice_reference not in invoice_array:
            invoice_array.append(lp.invoice_reference)
    bp_trans = payment_bpoint_models.BpointTransaction.objects.filter(crn1__in=invoice_array)
    for bp in bp_trans:
        if bp.action == 'payment':
            if bp.txn_number not in linked_payment_data['txn_pool']:
                linked_payment_data['txn_pool'][bp.txn_number] = Decimal('0.00')

            total_available = total_available + bp.amount
            linked_payment_data['txn_pool'][bp.txn_number] = linked_payment_data['txn_pool'][bp.txn_number] + bp.amount

        if bp.action == 'refund':
            if bp.original_txn not in linked_payment_data['txn_pool']:
                linked_payment_data['txn_pool'][bp.original_txn] = Decimal('0.00')

            total_available = total_available - bp.amount
            linked_payment_data['txn_pool'][bp.original_txn] = linked_payment_data['txn_pool'][bp.original_txn] - bp.amount
    linked_payment_data['total_available'] = str(total_available)
    return linked_payment_data

def basket_totals(basket_id):
    basket_obj = basket_models.Line.objects.filter(basket_id=basket_id)
    basket_total = Decimal('0.00')
    if basket_obj.count() > 0:
        try:
            for b in basket_obj:
                basket_total = basket_total + (b.price_incl_tax * b.quantity)
        except:
            print("Error Totaling Basket")
    return basket_total

@csrf_exempt
def get_basket_total(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
                 data = json.loads(request.POST.get('data', "{}"))
                 try:
                       basket_total = basket_totals(data['basket_id'])
                       jsondata['status'] = 200
                       jsondata['message'] = 'Success'
                       jsondata['data'] = {'basket_total': str(basket_total)}
                 except:
                       jsondata['status'] = 500
                       jsondata['message'] = "Basket Total Error"
                       jsondata['data'] = {}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def process_api_refund(request,apikey):
    print ("process_api_refund 1")
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    basket =None
    failed_refund = False
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
         if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
             data = json.loads(request.POST.get('data', "{}")) 
             basket_params = json.loads(request.POST.get("basket_parameters","{}"))
             customer_id = json.loads(request.POST.get("customer_id", None))
             return_url = request.POST.get("return_url", None)
             return_preload_url = request.POST.get("return_preload_url", None)
             user_logged_in  = request.POST.get("user_logged_in", None)

             customer = models.EmailUser.objects.get(id=customer_id)
             basket, basket_hash = utils.create_basket_session_v2(customer_id, basket_params)
             basket_obj = basket_models.Basket.objects.filter(id=basket.id)
             request.basket = basket_obj[0]
             system_id = basket.system.replace('S','0')
             booking_reference = basket.booking_reference_link
             basket_total = basket_totals(basket.id)
             # create checkout session

             checkout_params = {
                 'system': basket.system,
                 'fallback_url': request.build_absolute_uri('/'),
                 'return_url': return_url,
                 'return_preload_url': return_preload_url,
                 'force_redirect': True,
                 'proxy':  False,
                 'invoice_text': "Refund via system",
                 'session_type' : 'ledger_api',
                 'user_logged_in' : int(user_logged_in)
                 #'amount_override': float('1.00')
             }

             resp = utils.create_checkout_session(request,checkout_params)
             jsondata = process_refund_from_basket(request,basket_obj)
         else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

def process_refund_from_basket(request,basket_obj):
            jsondata = {'status': 404, 'message': 'No basket'}
            linked_payment_data = None
            basket_total = Decimal('0.00')
            basket = None
            basket_owner = None
            system_id = None
            system = None
            booking_reference = None
            new_invoices = []
            refund_txn = []
            refund_txn_failed = []
            order_response_global = False

            if basket_obj.count() > 0:
                basket=basket_obj[0]
                basket_total = basket_totals(basket.id)
                basket.save()
                basket_owner = basket_obj[0].owner
                system_id = basket_obj[0].system.replace('S','0')
                system = payment_models.OracleInterfaceSystem.objects.get(system_id=system_id)
                booking_reference = basket_obj[0].booking_reference_link
                linked_payment_data = get_linked_invoice_data_by_booking_reference(booking_reference,system_id)
            basket_total_positive = basket_total - basket_total - basket_total
            refund_tx_pool = {}
            print ('refunding for basket id --> '+str(basket.id)+' with amount '+str(basket_total))
            #basket_total_positive = Decimal('730.00')
            if basket_total_positive > Decimal(linked_payment_data['total_available']):
                print ("ERROR,  Not enough funds")
                return

            for tx in linked_payment_data['txn_pool']:
                txn_avail = linked_payment_data['txn_pool'][tx] - basket_total_positive
                if txn_avail >= 0:
                    refund_tx_pool[tx] = basket_total_positive
                    basket_total_positive = basket_total_positive - basket_total_positive
                if txn_avail < 0:
                    refund_tx_pool[tx] = (txn_avail + basket_total_positive)
                    basket_total_positive =  txn_avail - txn_avail - txn_avail

            count = 0
            # Prepare to send transactions to bpoint
            for tx in refund_tx_pool:
                count  = count + 1
                if refund_tx_pool[tx] > 0:
                      try: 
                           print ('refunding for txpool --> '+tx+' with amount '+str(refund_tx_pool[tx]))
                           b_total = Decimal('{:.2f}'.format(float(refund_tx_pool[tx])))
                           info = {'amount': Decimal('{:.2f}'.format(float(refund_tx_pool[tx]))), 'details' : 'Refund via system'}
                           invoice_reference=None
                           refund = None
                           invoice_reference=None
                           bpoint_obj=None

                           try:
                              bpoint_obj = payment_bpoint_models.BpointTransaction.objects.filter(txn_number=tx)
                              if bpoint_obj.count() > 0:
                                   bpoint = bpoint_obj[0]
                                   invoice_reference=bpoint.crn1
                                   refund = bpoint.refund(info,basket.owner)
                                   invoice_reference=bpoint.crn1
                                   invoice = Invoice.objects.get(reference=bpoint.crn1)
                                   payments_utils.update_payments(invoice.reference)
                                   refund_txn.append({'txn_number': refund.txn_number})
                           except Exception as e:
                              print ("EXCEPTION")
                              print (e)
                              failed_refund = True
                              #system = payment_models.OracleInterfaceSystem.objects.get(system_id=system_id)
                              refund_txn_failed.append({'booking_reference': booking_reference, 'amount': refund_tx_pool[tx],'invoice_reference': invoice_reference})
                              li = payment_models.LinkedInvoice.objects.filter(booking_reference=booking_reference,system_identifier=system)
                              payment_models.RefundFailed.objects.create(invoice_group=li[0].invoice_group_id,
                                                                         booking_reference=booking_reference,
                                                                         invoice_reference=invoice_reference,
                                                                         refund_amount=Decimal(refund_tx_pool[tx]),
                                                                         status=0,
                                                                         basket_json="{}",
                                                                         system_identifier=system,
                                                                        )

                           order_response_global = True        
                      except Exception as e:
                           order_response_global = False
                           print ("Refund Loop Exception"+str(tx))
                           print (e)

                else:
                    print ("Refund amount is zero")

            order_response = None
            try:
                order_response = utils.place_order_submission(request)
            except Exception as e:
                print ("ORDER RESPONSE EXCEPTION")
                print (e)

            new_order = Order.objects.get(basket=basket)
            new_order.user = basket.owner
            new_order.save()
            new_invoice = Invoice.objects.get(order_number=new_order.number)
            new_invoice.settlement_date = None
            new_invoice.save()
            new_invoices.append(new_invoice.reference) 

            for refund in refund_txn:
                invoice.voided = True
                invoice.save()
                bpoint_refund = payment_bpoint_models.BpointTransaction.objects.get(txn_number=refund['txn_number'])
                bpoint_refund.crn1 = new_invoice.reference
                bpoint_refund.save()
                payments_utils.update_payments(invoice.reference)

            payments_utils.update_payments(new_invoice.reference)
            for refund in refund_txn_failed:
                try:
                    lines = [{'ledger_description':'Refund assigned to unallocated pool',"quantity":1,"price_incl_tax":abs(refund['amount']),"oracle_code":settings.UNALLOCATED_ORACLE_CODE, 'line_status': 1}]
                    allocation_order = utils_ledger_payment_invoice.allocate_failedrefund_to_unallocated(request, booking_reference, lines, None, None,abs(refund['amount']),basket_owner, booking_reference, system.system_id)
                except Exception as e:
                    print (e)


            if order_response:
                jsondata['status'] = 200
                jsondata['message'] = 'success'
                jsondata['order_response'] = json.loads(order_response.content.decode("utf-8"))
                jsondata['data'] = {'invoice_reference': new_invoices}
            else:
               jsondata['status'] = 500
               jsondata['message'] = 'error'
               jsondata['order_response'] = {}
               jsondata['data'] = {}
            return jsondata


def process_zero(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    basket =None
    failed_refund = False
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            basket_hash = request.COOKIES.get('ledgergw_basket','')
            basket_hash_split = basket_hash.split("|")
            basket_obj = basket_models.Basket.objects.filter(id=basket_hash_split[0])
            order_response = utils.place_order_submission(request)
            print ("line 1269 needs to be look at as we added [0] to make sure nothing breaks in ledger/api.py")
            new_order = Order.objects.get(basket=basket_obj[0])
            new_invoice = Invoice.objects.get(order_number=new_order.number)

            if order_response:
                jsondata['status'] = 200
                jsondata['message'] = 'success'
                jsondata['order_response'] = json.loads(order_response.content.decode("utf-8"))
                #return order_response
            else:
               jsondata['status'] = 500
               jsondata['message'] = 'error'
               jsondata['order_response'] = {}
            #jsondata = process_refund_from_basket(request,basket_obj)

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response


def process_no(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    basket =None
    failed_refund = False
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            basket_hash = request.COOKIES.get('ledgergw_basket','')
            basket_hash_split = basket_hash.split("|")
            basket_obj = basket_models.Basket.objects.filter(id=basket_hash_split[0])
            if basket_obj.count() > 0:
                get_basket = basket_models.Basket.objects.get(id=basket_hash_split[0])
                get_basket.no_oracle =  True
                get_basket.save()
            order_response = utils.place_order_submission(request)
            new_order = Order.objects.get(basket=basket_obj)
            new_invoice = Invoice.objects.get(order_number=new_order.number)
            new_invoice.save()

            if order_response:
                jsondata['status'] = 200
                jsondata['message'] = 'success'
                jsondata['order_response'] = json.loads(order_response.content.decode("utf-8"))
                #return order_response
            else:
               jsondata['status'] = 500
               jsondata['message'] = 'error'
               jsondata['order_response'] = {}
            #jsondata = process_refund_from_basket(request,basket_obj)

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def process_create_future_invoice(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    basket =None
    failed_refund = False
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            checkout_session = CheckoutSessionData(request)
            data = json.loads(request.POST.get('data', "{}"))
            basket_id = request.POST.get('basket_id','')
            invoice_text = request.POST.get('invoice_text', '')
            return_preload_url = request.POST.get('return_preload_url', '')
            invoice_name = request.POST.get('invoice_name', '')
            due_date_string = request.POST.get('due_date', None)
            print ("DUE DATE")
            print (due_date_string)

            due_date = None
            if due_date_string:
                try:
                    due_date = datetime.strptime(due_date_string, "%d/%m/%Y")
                    print (due_date)
                except Exception as e:
                    print (e)
            
            basket_obj = basket_models.Basket.objects.filter(id=basket_id)
            if basket_obj.count() > 0:
                get_basket = basket_models.Basket.objects.get(id=basket_id)
            
            shipping_method = NoShippingRequired()
            shipping_charge = shipping_method.calculate(get_basket)

            otc = OrderTotalCalculator()
            order_total = otc.calculate(get_basket, shipping_charge)
            opm = OrderPlacementMixin()
            order_number = opm.generate_order_number(get_basket)
            opm.place_order(order_number, get_basket.owner, get_basket, None,shipping_method, shipping_charge, order_total, billing_address=None)
            get_basket.status = 'Saved'
            get_basket.notification_url = return_preload_url
            get_basket.save()

            crn_string = '{0}{1}'.format(systemid_check(get_basket.system),order_number)
            invoice = invoice_facade.create_invoice_crn(
                order_number,
                order_total.incl_tax,
                crn_string,
                get_basket.system,
                invoice_text,
                None,
                invoice_name,
                due_date
            )

            LinkedInvoiceCreate(invoice, get_basket.id)
            jsondata['status'] = 200
            jsondata['message'] = 'success'
            jsondata['data'] = {'order': order_number, 'basket_id': get_basket.id, 'invoice': invoice.reference}

            #   jsondata['status'] = 500
            #   jsondata['message'] = 'error'
            #   jsondata['order_response'] = {}

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def delete_card_token(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    basket =None
    failed_refund = False
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            card_token_id = request.POST.get('card_token_id', None)
            user_logged_in = request.POST.get('user_logged_in', None)
            basket_hash = request.POST.get('basket_hash', None)

            try:
                basket_id = Signer(sep='|').unsign(basket_hash)                   
                basket = Basket.objects.get(
                    pk=basket_id
                )   
                user_id = basket.owner.id
            except:
                #defaults to provided logged in user if issue with basket retrieval (for compatibility with old ledger api client implementations as well)
                user_id = int(user_logged_in)

            PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE = request.POST.get('PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE',None)
            email_user_obj = models.EmailUser.objects.filter(id=user_id)
            user = None
            if email_user_obj.count() > 0:
                user=email_user_obj[0]
            
            bt = BpointToken.objects.filter(user=user,id=int(card_token_id),system_id=PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)
            if bt.count() > 0:
                for b in bt:
                    b.delete()
                jsondata['status'] = 200
                jsondata['message'] = 'success'
             
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def get_primary_card_token_for_user(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}    
   
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            user_id = data['user_id']
            PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE = request.POST.get('PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE',None)
            email_user_obj = models.EmailUser.objects.filter(id=int(user_id))
            user = None
            if email_user_obj.count() > 0:
                user=email_user_obj[0]

            primary_card_id = None
            if user:
                bpp = payment_bpoint_models.BpointTokenPrimary.objects.filter(user=user) 
                if bpp.count() > 0:
                    primary_card_id = bpp[0].bpoint_token.id

            jsondata['primary_card'] = primary_card_id
            jsondata['status'] = 200
            jsondata['message'] = 'success'
 
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def create_hpp_preauth_url(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    
    basket =None
    failed_refund = False
    card_tokens = []
    invoice_text = None

    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            print ("C 10")
            data = json.loads(request.POST.get('data', "{}"))
            user_logged_in = request.POST.get('user_logged_in', None)
            PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE = request.POST.get('PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE',None)
            PAYMENT_INTERFACE_REDIRECT_URL = request.POST.get('PAYMENT_INTERFACE_REDIRECT_URL',None)
            print ("C 11")
            ois = payment_models.OracleInterfaceSystem.objects.filter(system_id=PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)
            print (ois)
            payment_gateway_type = ois[0].payment_gateway_type
            email_user_obj = models.EmailUser.objects.filter(id=int(user_logged_in))
            system_id = ois[0].system_id
            print ("C 12")
            user = None
            if email_user_obj.count() > 0:
                user=email_user_obj[0]

            if payment_gateway_type == 'hpp_redirect':
                print ("C 12.1")
                lines = []
                lines.append({'ledger_description':str("Preauth Request"),"quantity":1, "price_excl_tax": Decimal('{:.2f}'.format(float('0.91'))),"price_incl_tax":Decimal('{:.2f}'.format(float('1.00'))),"oracle_code":str(settings.UNALLOCATED_ORACLE_CODE), 'line_status': 1})
                print ("C 12.2")
                basket_params = {
                    'products': lines,
                    'vouchers': [],
                    'system': system_id,
                    'custom_basket': True,
                    'booking_reference': "USER-"+user_logged_in,
                    'booking_reference_link': "USER-"+user_logged_in,
                    'custom_basket': True,
                    'tax_override': True,
                    'line_status': True
                }
                print ("C 12.3")
                # basket, basket_hash = create_basket_session(request, basket_params)
                basket, basket_hash = utils.create_basket_session_v2(user_logged_in, basket_params)
                basket_obj = basket_models.Basket.objects.get(id=basket.id)
                print ("C 12.3.0")
                print (PAYMENT_INTERFACE_REDIRECT_URL)
                basket_obj.success_return_url = PAYMENT_INTERFACE_REDIRECT_URL
                basket_obj.save()
                print ("C 12.3.1")
                if invoice_text is None:
                    invoice_text='PreAuth via system'
                print ("C 12.3.2")
                ci = utils_ledger_payment_invoice.CreateInvoiceBasket()     
                print ("C 12.4")                           
                if system_id:
                    ci.system = system_id
                print ("C 12.5")
                order  = ci.create_invoice_and_order(basket, total=None, shipping_method='No shipping required',shipping_charge=False, user=user, status='Submitted', invoice_text=invoice_text,)
                new_invoice = Invoice.objects.get(order_number=order.number)
                print ("C 12.6")
                # update_payments(new_invoice.reference)

                print ("C 13")
                print (ois)
                username = ois[0].bpoint_username
                password = ois[0].bpoint_password
                merchant = ois[0].bpoint_merchant_num
                biller_code = ois[0].bpoint_biller_code  
                currency = ois[0].bpoint_currency    
                print (username)
                missing = [k for k,v in {
                    "BPOINT_USERNAME": username,
                    "BPOINT_PASSWORD": password,
                    "BPOINT_MERCHANT": merchant,
                    "BPOINT_BILLER_CODE": biller_code,
                }.items() if not v]
                if missing:
                    print(f"Missing required environment variables: {', '.join(missing)}", file=sys.stderr)
                    sys.exit(2)
    
                print ("C 14")
                # auth_header = self.build_basic_auth(username, merchant, password)
                raw = f"{username}|{merchant}:{password}".encode("utf-8")
                auth_header = "Basic " + base64.b64encode(raw).decode("ascii")

                print ("C 14.1")
                authkeyurl = settings.BPOINT_HPP_BASE_URL+"/txns/authkeys"
                print ("C 14.2")
                headers = {
                    "Authorization": auth_header,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                }
                print ("C 14.3")

                payload = {}    
                try:         
                    resp = requests.post(authkeyurl, headers=headers, data=json.dumps(payload), timeout=30)
                except Exception as e:
                    print (e)
                    
                print ("C 15")
                try:
                    data = resp.json()
                except Exception:
                    data = {"raw": resp.text}

                if not resp.ok:
                    raise RuntimeError(
                        f"Create Payment Request failed (HTTP {resp.status_code}): {data}"
                    )
                print ("C 16")
                authkey = data.get('authkey')
                print ("C 16.1")
                ## Create transaction details
                attachtransdetailsurl = settings.BPOINT_HPP_BASE_URL+"/txns/authkeys/{}/txn-details".format(authkey)
                print ("C 16.2")
                payload ={
                        "action": "PreAuth",
                        "type": "Internet",
                        "subType": "Single",
                        "amount": 100,
                        "billerCode": biller_code,
                        "crn1" : new_invoice.reference,
                        "crn2": "",                                        
                        "merchantReference": basket.basket_token,
                        "currency": currency,
                        "bypass3ds": False,
                        "storeCard": True,
                        "testMode": ois[0].bpoint_test,                                    
                        "tokenisationMode": "All" # or None when not logged in
                        }
                print ("C 16.3")
                resp = requests.put(attachtransdetailsurl, headers=headers, data=json.dumps(payload), timeout=30)
                print ("C 17")
                try:
                    data = resp.json()
                except Exception:
                    data = {"raw": resp.text}

                if not resp.ok:
                    raise RuntimeError(
                        f"Create Payment Request failed (HTTP {resp.status_code}): {data}"
                    )
                print ("C 18")
                attach_hpp_config_url = settings.BPOINT_HPP_BASE_URL+"/txns/authkeys/{}/hpp-configuration-with-webhook".format(authkey)
                payload ={
                    "redirectionUrl": settings.BPOINT_REDIRECT_URL+"/ledger/payments/payment-triage/{}/".format(basket.basket_token),
                    "tokeniseTxnCheckBoxDefaultValue": False,
                    "hideCRN1": True,
                    # "hideCRN2": False,
                    # "hideCRN3": False,
                    "hideBillerCode": True,
                    # "returnBarLabel": "Go Back",
                    # "returnBarUrl": "https://xxx.dbca.wa.gov.au/api/test",
                    "webhook": {
                        "url": settings.BPOINT_WEBHOOK_URL+"/ledger/payments/api/bpoint-webhook/payment-success/{}/".format(basket.basket_token),                                                                                
                        "version": "5"
                        } 
                    }
                resp = requests.put(attach_hpp_config_url, headers=headers, data=json.dumps(payload), timeout=30)
                
                try:
                    data = resp.json()
                except Exception:
                    data = {"raw": resp.text}
                print ("C 19")                            
                if not resp.ok:
                    raise RuntimeError(
                        f"Create Payment Request failed (HTTP {resp.status_code}): {data}"
                    )
                #return Response({"hpp_redirect_url": data, "status": 200})                    
                print ("C 20")   
                print (data)

            jsondata['hpp_redirect_url'] = data            
            jsondata['payment_gateway_type'] = payment_gateway_type
            jsondata['status'] = 200
            jsondata['message'] = 'success'
 
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response



@csrf_exempt
def get_card_tokens_for_user(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    
    basket =None
    failed_refund = False
    card_tokens = []

    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            user_logged_in = request.POST.get('user_logged_in', None)
            PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE = request.POST.get('PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE',None)
            OracleInterfaceSystem = payment_models.OracleInterfaceSystem.objects.filter(system_id=PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)
            
            payment_gateway_type = OracleInterfaceSystem[0].payment_gateway_type

            basket_hash = request.POST.get('basket_hash', None)
            
            try:
                basket_id = Signer(sep='|').unsign(basket_hash)                   
                basket = Basket.objects.get(
                    pk=basket_id
                )   
                user_id = basket.owner.id
            except:
                #defaults to provided logged in user if issue with basket retrieval (for compatibility with old ledger api client implementations as well)
                user_id = int(user_logged_in)

            email_user_obj = models.EmailUser.objects.filter(id=user_id)
            user = None
            if email_user_obj.count() > 0:
                user=email_user_obj[0]

            primary_card_id = None
            if user:
                bpp = payment_bpoint_models.BpointTokenPrimary.objects.filter(user=user) 
                if bpp.count() > 0:
                    primary_card_id = bpp[0].bpoint_token.id

            bt = BpointToken.objects.filter(user=user,system_id=PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)
            if bt.count() > 0:
                for b in bt:
                    card_tokens.append({'id' : b.id,  'last_digits' : b.last_digits,'expiry_date' : b.expiry_date.strftime("%m/%y"), 'card_type' : b.get_card_type_display()})

            jsondata['card_tokens'] = card_tokens
            jsondata['primary_card'] = primary_card_id
            jsondata['payment_gateway_type'] = payment_gateway_type
            jsondata['status'] = 200
            jsondata['message'] = 'success'
 
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def create_store_card_token(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}  

    card_tokens = []
    token = None
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            payload = json.loads(request.POST.get('payload', "{}"))            
            try:                                
                 
                if len(payload['number']) != 16:
                    raise ValidationError("Invalid card number")
                
                form_data = {
                    'expiry_month_0': payload['expiry_month_0'],
                    'expiry_month_1': payload['expiry_month_1'],
                    'ccv': payload['ccv'],
                    'number': payload['number']
                }

                # Validate card data using BankcardForm from oscar payments
                bankcard_form = payment_forms.BankcardForm(form_data)            
                if not bankcard_form.is_valid():
                    errors = bankcard_form.errors
                    for e in errors:
                        raise serializers.ValidationError(errors.get(e)[0])

                user_logged_in = request.POST.get('user_logged_in', None)
                PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE = request.POST.get('PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE',None)
                ois = payment_models.OracleInterfaceSystem.objects.filter(integration_type='bpoint_api',enabled=True,system_id=PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)
                if ois.count() > 0:
                    oracle_system = ois[0]
                    email_user_obj = models.EmailUser.objects.filter(id=int(user_logged_in))
                    user = None
                    if email_user_obj.count() > 0:
                        user=email_user_obj[0]

                    if user:

                        bpoint_facade = Facade()                           
                        bpoint_facade.gateway = Gateway(
                                oracle_system.bpoint_username,
                                oracle_system.bpoint_password,
                                oracle_system.bpoint_merchant_num,
                                oracle_system.bpoint_currency,
                                oracle_system.bpoint_biller_code,
                                oracle_system.bpoint_test,
                                oracle_system.id
                        )

                        token = bpoint_facade.create_token(user, 'USER'+str(user.id), bankcard_form.bankcard, True, PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)

                        jsondata = {'status': 200, 'message': 'Success'} 


            except Exception as e:
                jsondata = {'status': 500, 'message': 'Issue creating token : '+str(e), 'error': str(e)} 
                print ("EXCEPTION")
                print (e)
                    
            # bt = BpointToken.objects.filter(user=user,system_id=PAYMENT_INTERFACE_SYSTEM_PROJECT_CODE)
            # if bt.count() > 0:
            #    for b in bt:
            #        card_tokens.append({'id' : b.id,  'last_digits' : b.last_digits,'expiry_date' : b.expiry_date.strftime("%m/%y"), 'card_type' : b.get_card_type_display()})

            #jsondata['card_tokens'] = card_tokens
            #jsondata['status'] = 200
            #jsondata['message'] = 'success'
 
    response = HttpResponse(json.dumps(jsondata), content_type='application/json', status=jsondata['status'])
    return response

@csrf_exempt
def set_primary_card(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}  

    card_tokens = []
    token = None
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            payload = json.loads(request.POST.get('payload', "{}"))
            user_logged_in  = request.POST.get("user_logged_in", None)

            try:                
                eu = models.EmailUser.objects.get(id=user_logged_in)                
                bpp = payment_bpoint_models.BpointTokenPrimary.objects.filter(user=eu)                

                if int(payload['default_card_id']) > 0:
                    bp_token = payment_bpoint_models.BpointToken.objects.get(id=int(payload['default_card_id']))                
                    

                    if bpp.count() > 0:
                        bpp_obj = payment_bpoint_models.BpointTokenPrimary.objects.get(id=bpp[0].id)
                        bpp_obj.user = eu
                        bpp_obj.bpoint_token = bp_token
                        bpp_obj.save()
                    else:
                        payment_bpoint_models.BpointTokenPrimary.objects.create(user=eu,bpoint_token = bp_token)
                else:
                    bpp = payment_bpoint_models.BpointTokenPrimary.objects.filter(user=eu).delete()

                jsondata = {'status': 200, 'message': 'Success'}

            except Exception as e:
                jsondata = {'status': 500, 'message': 'Issue creating token : '+str(e), 'error': str(e)} 
                print ("EXCEPTION")
                print (e)
 
    response = HttpResponse(json.dumps(jsondata), content_type='application/json', status=jsondata['status'])
    return response

@csrf_exempt
def get_primary_card(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}

    card_tokens = []
    token = None
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            payload = json.loads(request.POST.get('payload', "{}"))
            user_id = json.loads(request.POST.get('user_id',"{}"))
            user_logged_in  = request.POST.get("user_logged_in", None)

            try:
                eu = models.EmailUser.objects.get(id=user_id)
                bpp = payment_bpoint_models.BpointTokenPrimary.objects.filter(user=eu)

                jsondata = {'status': 404, 'message': 'Token not found'}

                if bpp.count() > 0:
                    bpp_obj = payment_bpoint_models.BpointTokenPrimary.objects.get(id=bpp[0].id)
                    jsondata = {'status': 200, 'message': 'Success', 'data': {'token_id': bpp_obj[0].bpoint_token} }

            except Exception as e:
                jsondata = {'status': 500, 'message': 'Issue creating token : '+str(e), 'error': str(e)}
                print ("EXCEPTION")
                print (e)

    response = HttpResponse(json.dumps(jsondata), content_type='application/json', status=jsondata['status'])
    return response

def process_refund(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    invoice_json = {}
    basket =None
    failed_refund = False
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            data = json.loads(request.POST.get('data', "{}"))
            basket_hash = request.COOKIES.get('ledgergw_basket','')
            basket_hash_split = basket_hash.split("|")
            basket_obj = basket_models.Basket.objects.filter(id=basket_hash_split[0])
            jsondata = process_refund_from_basket(request,basket_obj)
            #return resp
            #linked_payment_data = None
            #if basket_obj.count() > 0:
            #    basket=basket_obj[0]
            #    basket.save()
            #    system_id = basket_obj[0].system.replace('S','0')
            #    booking_reference = basket_obj[0].booking_reference_link
            #    linked_payment_data = get_linked_invoice_data_by_booking_reference(booking_reference,system_id)
            #basket_total_positive = basket_total - basket_total - basket_total 
            #refund_tx_pool = {}
            ##basket_total_positive = Decimal('730.00')

            #if basket_total_positive > Decimal(linked_payment_data['total_available']):
            #    print ("ERROR,  Not enough funds")
            #    return
            #for tx in linked_payment_data['txn_pool']:
            #    txn_avail = linked_payment_data['txn_pool'][tx] - basket_total_positive
            #    if txn_avail > 0:
            #        refund_tx_pool[tx] = basket_total_positive
            #        basket_total_positive = basket_total_positive - basket_total_positive 
            #    if txn_avail < 0:
            #        refund_tx_pool[tx] = (txn_avail + basket_total_positive)
            #        basket_total_positive =  txn_avail - txn_avail - txn_avail


            ## Prepare to send transactions to bpoint        
            #for tx in refund_tx_pool:
            #    if refund_tx_pool[tx] > 0:
            #          print ('refunding for txpool --> '+tx+' with amount '+str(refund_tx_pool[tx]))                      
            #          b_total =  Decimal('{:.2f}'.format(float(refund_tx_pool[tx])))
            #          info = {'amount': Decimal('{:.2f}'.format(float(refund_tx_pool[tx]))), 'details' : 'Refund via system'}
            #          try:
            #             bpoint_obj = payment_bpoint_models.BpointTransaction.objects.filter(txn_number=tx)
            #             if bpoint_obj.count() > 0:
            #                  bpoint = bpoint_obj[0]
            #                  refund = bpoint.refund(info,basket.owner)
            #                  invoice = Invoice.objects.get(reference=bpoint.crn1)
            #                  payments_utils.update_payments(invoice.reference)
            #          except Exception as e:
            #             print (e)
            #             failed_refund = True
            #             #booking_invoice = BookingInvoice.objects.filter(booking=booking.old_booking).order_by('id')
            #             #for bi in booking_invoice:
            #             #    invoice = Invoice.objects.get(reference=bi.invoice_reference)
            #             #RefundFailed.objects.create(booking=booking, invoice_reference=invoice.reference, refund_amount=b_total,status=0)
            #          order_response = None
            #          try:
            #              order_response = utils.place_order_submission(request)
            #          except Exception as e:
            #              print ("ORDER RESPONSE EXCEPTION")
            #              print (e)

            #          new_order = Order.objects.get(basket=basket)
            #          new_invoice = Invoice.objects.get(order_number=new_order.number)
            #          new_invoice.settlement_date = None
            #          new_invoice.save()
            #          if refund:
            #               invoice.voided = True
            #               invoice.save()
            #               bpoint_refund = payment_bpoint_models.BpointTransaction.objects.get(txn_number=refund.txn_number)
            #               bpoint_refund.crn1 = new_invoice.reference
            #               bpoint_refund.save()
            #               payments_utils.update_payments(invoice.reference)
            #          payments_utils.update_payments(new_invoice.reference)
            #          if order_response:
            #              jsondata['status'] = 200
            #              jsondata['message'] = 'success'
            #              jsondata['order_response'] = json.loads(order_response.content.decode("utf-8"))
                      #return order_response
            #basket = basket_models.Basket.objects.get(id=basket_hash_split[0])

            #print (basket)

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

def ip_check(request):
    ledger_json  = {}
    ipaddress = ledgerapi_utils.get_client_ip(request)
    jsondata = {'status': 200, 'ipaddress': str(ipaddress)}
    return HttpResponse(json.dumps(jsondata), content_type='application/json')


class SettlementReportView(views.APIView):
    renderer_classes = (JSONRenderer,)

    def get(self, request, format=None):
        try:
            http_status = status.HTTP_200_OK
            # parse and validate data
            system = request.GET.get('system')

            ois = payment_models.OracleInterfaceSystem.objects.filter(system_id=system)
            if ois.count() > 0:            
                isp = payments_utils.get_oracle_interface_system_permissions(system,self.request.user.email)    
                if isp["reports_access"] is True or isp["all_access"] is True:
                    report = None
                    data = {
                        "date_from": request.GET.get('from_date'),
                        "date_to": request.GET.get('to_date'),
                    }
                    serializer = SettlementReportSerializer(data=data)
                    serializer.is_valid(raise_exception=True)

                    
                    diff_between_dates = (serializer.validated_data['date_to'] - serializer.validated_data['date_from'])
                    diff_between_dates_in_days = diff_between_dates.days
                    if diff_between_dates_in_days > 31:
                        raise serializers.ValidationError('This report has a max limit of 31 days.  Please try a smaller date range.')

                    if diff_between_dates_in_days < 0:
                        raise serializers.ValidationError('There is an error with the dates you entered.   Please check your dates and try again.')

                    filename = 'Settlement Report-{}-{}'.format(str(serializer.validated_data['date_from']),serializer.validated_data['date_to'])

                    # Generate Report
                    report = reports.booking_bpoint_settlement_report(serializer.validated_data['date_from'],serializer.validated_data['date_to'],system)
                    if report:
                        response = HttpResponse(FileWrapper(report), content_type='text/csv')
                        response['Content-Disposition'] = 'attachment; filename="{}.csv"'.format(filename)
                        return response
                    else:
                        raise serializers.ValidationError('No report was generated.')
                else:
                    raise serializers.ValidationError('Forbidden Access.')
        except serializers.ValidationError:
            raise
        except Exception as e:
            traceback.print_exc()

class ItemisedTransactionReportView(views.APIView):
    renderer_classes = (JSONRenderer,)

    def get(self, request, format=None):
        try:
            http_status = status.HTTP_200_OK
            # parse and validate data
            system = request.GET.get('system')
            ois = payment_models.OracleInterfaceSystem.objects.filter(system_id=system)
            if ois.count() > 0:            
                isp = payments_utils.get_oracle_interface_system_permissions(system,self.request.user.email)    
                if isp["reports_access"] is True or isp["all_access"] is True:

                    report = None
                    data = {
                        "date_to": request.GET.get('settlement_date_to'),
                        "date_from": request.GET.get('settlement_date_from'),
                    }
                    

                    serializer = ItemisedSettlementReportSerializer(data=data)
                    serializer.is_valid(raise_exception=True)
                    
                    diff_between_dates = (serializer.validated_data['date_to'] - serializer.validated_data['date_from'])
                    diff_between_dates_in_days = diff_between_dates.days
                    if diff_between_dates_in_days > 31:
                        raise serializers.ValidationError('This report has a max limit of 31 days.  Please try a smaller date range.')
                        
                    if diff_between_dates_in_days < 0:
                        raise serializers.ValidationError('There is an error with the dates you entered.   Please check your dates and try again.')
                        
                    filename = 'Itemised-Transaction-Report-from-{}-to-{}'.format(serializer.validated_data['date_from'].strftime("%Y-%m-%d"),serializer.validated_data['date_to'].strftime("%Y-%m-%d"))
                    # Generate Report
                    report = reports.itemised_transaction_report(serializer.validated_data['date_from'],serializer.validated_data['date_to'],system)
                    if report:
                        response = HttpResponse(FileWrapper(report), content_type='text/csv')
                        response['Content-Disposition'] = 'attachment; filename="{}.csv"'.format(filename)
                        return response
                    else:
                        raise serializers.ValidationError('No report was generated.')                        
                else:
                    raise serializers.ValidationError('Forbidden Access.') 
                    
        except serializers.ValidationError:
            raise
        except Exception as e:
            traceback.print_exc()

class RefundsReportView(views.APIView):
    renderer_classes = (JSONRenderer,)

    def get(self, request, format=None):
        try:
            http_status = status.HTTP_200_OK
            # parse and validate data
            report = None
            system = request.GET.get('system')

            ois = payment_models.OracleInterfaceSystem.objects.filter(system_id=system)
            if ois.count() > 0:            
                isp = payments_utils.get_oracle_interface_system_permissions(system,self.request.user.email)    
                if isp["reports_access"] is True or isp["all_access"] is True:

                    data = {
                        "start": request.GET.get('start'),
                        "end": request.GET.get('end'),
                    }
                    serializer = ReportSerializer(data=data)
                    serializer.is_valid(raise_exception=True)
                    filename = 'Refunds Report-{}-{}'.format(str(serializer.validated_data['start']), str(serializer.validated_data['end']))
                    # Generate Report
                    report = reports.booking_refunds(serializer.validated_data['start'], serializer.validated_data['end'],system)
                    if report:
                        response = HttpResponse(FileWrapper(report), content_type='text/csv')
                        response['Content-Disposition'] = 'attachment; filename="{}.csv"'.format(filename)
                        return response
                    else:
                        raise serializers.ValidationError('No report was generated.')
                else:
                    raise serializers.ValidationError('Forbidden Access.')                     
        except serializers.ValidationError:
            raise
        except Exception as e:
            print (e)
            traceback.print_exc()


class OracleJob(views.APIView):
    renderer_classes = [JSONRenderer, ]

    def get(self, request, format=None):
        try:
            system = request.GET.get('system')
            ois = payment_models.OracleInterfaceSystem.objects.filter(system_id=system)
            if ois.count() > 0:            
                isp = payments_utils.get_oracle_interface_system_permissions(system,request.user.email)    
                if isp["reports_access"] is True or isp["all_access"] is True:

                    ois = payment_models.OracleInterfaceSystem.objects.filter(integration_type='bpoint_api', enabled=True, system_id=system)
                    data = {
                        "date": request.GET.get("date"),
                        "override": request.GET.get("override")
                    }
                    
                    serializer = OracleSerializer(data=data)
                    serializer.is_valid(raise_exception=True)
                    ledgergw_utils.oracle_integration(serializer.validated_data['date'].strftime('%Y-%m-%d'), serializer.validated_data['override'], system, ois[0].system_name)
                    data = {'successful': True}
                    return Response(data)
                else:
                    raise serializers.ValidationError('Forbidden Access.')                       
        except serializers.ValidationError:
            print(traceback.print_exc())
            raise
        except ValidationError as e:
            raise serializers.ValidationError(repr(e.error_dict))
        except Exception as e:
            print(traceback.print_exc())
            raise serializers.ValidationError(str(e[0]))


def get_countries(request):
     resp = {'status': 404, 'data': {}, 'message': ''}
     countries_list = []
     countries = models.Country.objects.all() 
     for c in countries:
         countries_list.append({'country_name' : c.printable_name, 'country_code' : c.iso_3166_1_a2 })
     resp['data'] = countries_list
     return HttpResponse(json.dumps(resp), content_type='application/json')


@csrf_exempt
def cancel_invoice(request,apikey):
    # Due to auth2,  given_name and last_name are auto populated by auth2
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        invoice_reference = request.POST.get('invoice_reference','')
        api_key_obj = ledgerapi_models.API.objects.filter(api_key=apikey,active=1)
        api_key_obj_update_key = "{} ({}) ".format(api_key_obj[0].system_id,api_key_obj[0].id)       
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            try:
                    if Invoice.objects.filter(reference=invoice_reference, voided=False).count() > 0:                                    
                        inv = Invoice.objects.filter(reference=invoice_reference)
                        for i in inv:
                            i.voided=True
                            i.save()
                        inv = UnpaidInvoice.objects.filter(invoice_reference=invoice_reference).update(voided=True)                        
                        return HttpResponse(json.dumps({'status': 200, 'message': 'success'}), content_type='application/json', status=200)
                    else:
                        return HttpResponse(json.dumps({'status': 404, 'message': 'Invoice not found'}), content_type='application/json', status=404)
                
            except Exception as e:
                jsondata['status'] = 501
                jsondata['message'] = 'Error'     
                jsondata['data'] = {'message': str(e)}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json', status=jsondata['status'])
    return response

@csrf_exempt
def change_user_invoice_ownership(request,apikey):
    # Due to auth2,  given_name and last_name are auto populated by auth2
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        current_email = request.POST.get('current_email','')
        new_email = request.POST.get('new_email','')
        print (new_email)
        api_key_obj = ledgerapi_models.API.objects.filter(api_key=apikey,active=1)
        api_key_obj_update_key = "{} ({}) ".format(api_key_obj[0].system_id,api_key_obj[0].id)        
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            try:    
                    eu = models.EmailUser.objects.filter(email__iexact=current_email)
                    ne = models.EmailUser.objects.filter(email__iexact=new_email)

                    if eu.count() > 0 and ne.count() > 0:
                        user_orders = Order.objects.filter(user=eu[0])
                        for order in user_orders:
                            print (order.number)
                            invoices = Invoice.objects.filter(order_number=order.number)
                            for invoice in invoices:
                                invoice_systemid = invoice.reference[0:4]
                                if api_key_obj[0].system_id == invoice_systemid:  
                                    print ("Found Invoice :{} to change user ownership".format(invoice.reference))                                                               
                                    order.user = ne[0]
                                    order.save()
                                    models.EmailUserChangeLog.objects.create(emailuser=eu[0], change_key="moveinvoice", change_value="ledger_api_client_"+api_key_obj_update_key+": "+invoice.reference+" to "+ne[0].email,change_by=None)


                        return HttpResponse(json.dumps({'status': 200, 'message': 'success'}), content_type='application/json', status=200)
 
                    return HttpResponse(json.dumps({'status': 404, 'message': 'User rename issue'}), content_type='application/json', status=404)    

            except Exception as e:
                jsondata['status'] = 501
                jsondata['message'] = 'Error'     
                jsondata['data'] = {'message': str(e)}
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json', status=jsondata['status'])
    return response

@csrf_exempt
def create_get_emailuser(request,apikey):
    # Due to auth2,  given_name and last_name are auto populated by auth2
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        api_key_obj = ledgerapi_models.API.objects.filter(api_key=apikey,active=1)
        api_key_obj_update_key = "{} ({}) ".format(api_key_obj[0].system_id,api_key_obj[0].id)        
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            try:
                data = json.loads(request.POST.get('data', "{}"))
                email = data['email']
 
                regex_one_dot = '^[a-z0-9\._+\-]+[@][\w\-]+[.]\w+$'  
                regex_two_dot = '^[a-z0-9\._+\-]+[@][\w\-]+[.]\w+[.]\w+$'
                regex_three_dot = '^[a-z0-9\._+\-]+[@]\w+[.]\w{2,3}[.]\w{2,3}\w[.]\w{2}$'
                regex_four_dot = '^[a-z0-9\._+\-]+[@][\w\-]+[.][\w\-]+[.]\w+[.]\w+$'
                regex_five_dot = '^[a-z0-9\._+\-]+[@][\w\-]+[.][\w\-]+[.][\w\-]+[.]\w+[.]\w+$'

                if re.match(regex_one_dot,email) or re.match(regex_two_dot,email) or re.match(regex_three_dot,email) or re.match(regex_four_dot,email) or re.match(regex_five_dot,email):
                    print ("Valid Email Address")
                else:
                    raise ValidationError('Error: the email address provided is invalid.')                                      
                
                eu = models.EmailUser.objects.filter(email__iexact=email)
                status = ''
                if eu.count():
                    status = 'existing'
                    emailuser = eu[0]                    
                else:
                    status = 'new'
                    emailuser = models.EmailUser.objects.create_user(email)
                    models.EmailUserChangeLog.objects.create(emailuser=emailuser, change_key="create_email", change_value="ledger_api_client_"+api_key_obj_update_key+": "+email,change_by=None)
                
                dob_str = ''         
                if emailuser.dob:
                    dob_str = emailuser.dob.strftime('%d/%m/%Y')
                    
                jsondata['status'] = 200
                jsondata['message'] = 'Success'     
                jsondata['data'] = {'emailuser_id': emailuser.id, 
                                    'email': emailuser.email,
                                    'record_status': status, 
                                    'title': emailuser.title,
                                    'dob': dob_str, 
                                    'phone_number': emailuser.phone_number, 
                                    'mobile_number': emailuser.mobile_number, 
                                    }
            except Exception as e:
                jsondata['status'] = 501
                jsondata['message'] = 'Error'     
                jsondata['data'] = {'message': str(e)}

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response


@csrf_exempt
def create_organisation(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            try:
                data = json.loads(request.POST.get('data', "{}"))
                organisation_name = data['organisation_name']
                organisation_abn = data['organisation_abn']
            
                organisation_id = models.Organisation.objects.create(name=organisation_name, abn=organisation_abn)

                jsondata['status'] = 200
                jsondata['message'] = 'Success'     
                jsondata['data'] = {'organisation_id': organisation_id}
            except Exception as e:
                jsondata['status'] = 501
                jsondata['message'] = 'Error'     
                jsondata['data'] = {'message': str(e)}

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def update_organisation(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            data = json.loads(request.POST.get('data', "{}"))            
            organisation_id = None
            organisation_name = None
            organisation_abn = None
            organisation_email = None
            organisation_trading_name = None
            postal_address = None
            billing_address = None

            if 'organisation_id' in data:                
                organisation_id = data['organisation_id']
            if 'organisation_name' in data:
                organisation_name = data['organisation_name']
            if 'organisation_abn' in data:
                organisation_abn = data['organisation_abn']   
            if 'organisation_email' in data:
                organisation_email = data['organisation_email'] 
            if 'organisation_trading_name' in data:
                organisation_trading_name = data['organisation_trading_name']       
            if 'postal_address' in data:     
                postal_address = data['postal_address']                
            if 'billing_address' in data:     
                billing_address = data['billing_address']    
                                                        
            if models.Organisation.objects.filter(id=organisation_id).count() > 0:
                    org_obj = models.Organisation.objects.get(id=organisation_id)
                    if organisation_name:
                        org_obj.name = ledgergw_utils.remove_html_tags(organisation_name)
                    if organisation_abn:
                        org_obj.abn = ledgergw_utils.remove_html_tags(organisation_abn)                                    
                    if organisation_email:
                        org_obj.email = ledgergw_utils.remove_html_tags(organisation_email)
                    if organisation_trading_name:
                        org_obj.trading_name = ledgergw_utils.remove_html_tags(organisation_trading_name)                                
                    if postal_address:

                        if Country.objects.filter(iso_3166_1_a2=postal_address['postal_country']).count() > 0:
                            pass
                        else:
                            postal_address['postal_country'] = "AU" 

                        if org_obj.postal_address:
                            org_obj.postal_address.line1 = ledgergw_utils.remove_html_tags(postal_address['postal_line1'])
                            org_obj.postal_address.locality = ledgergw_utils.remove_html_tags(postal_address['postal_locality'])
                            org_obj.postal_address.state = ledgergw_utils.remove_html_tags(postal_address['postal_state'])
                            org_obj.postal_address.postcode = ledgergw_utils.remove_html_tags(postal_address['postal_postcode'])
                            org_obj.postal_address.country = ledgergw_utils.remove_html_tags(postal_address['postal_country'])
                            org_obj.postal_address.save()                            
                        else:                            
                            try:
                                postal_address = models.OrganisationAddress.objects.create(organisation=org_obj,
                                                  line1=ledgergw_utils.remove_html_tags(postal_address['postal_line1']),
                                                  locality=ledgergw_utils.remove_html_tags(postal_address['postal_locality']),
                                                  state=ledgergw_utils.remove_html_tags(postal_address['postal_state']),
                                                  postcode=ledgergw_utils.remove_html_tags(postal_address['postal_postcode']),
                                                  country=ledgergw_utils.remove_html_tags(postal_address['postal_country']),
                                                 )    
                                org_obj.postal_address = postal_address                            
                            except Exception as e:
                                print ("ERROR: Saving Organisation Address")
                                print (e)
                                jsondata['status'] = 500
                                jsondata['message'] = 'error saving organisation postal address details'
                                jsondata['data'] = {"message": "error saving organisation postal address details"}

                            #org_obj.postal_address = postal_address
                            #org_obj.postal_address.save()                            

                    if billing_address:
                        if Country.objects.filter(iso_3166_1_a2=billing_address['billing_country']).count() > 0:
                            pass
                        else:
                            billing_address['billing_country'] = "AU" 

                        if org_obj.billing_address:
                            org_obj.billing_address.line1 = ledgergw_utils.remove_html_tags(billing_address['billing_line1'])
                            org_obj.billing_address.locality = ledgergw_utils.remove_html_tags(billing_address['billing_locality'])
                            org_obj.billing_address.state = ledgergw_utils.remove_html_tags(billing_address['billing_state'])
                            org_obj.billing_address.postcode = ledgergw_utils.remove_html_tags(billing_address['billing_postcode'])
                            org_obj.billing_address.country = ledgergw_utils.remove_html_tags(billing_address['billing_country'])
                            org_obj.billing_address.save()                            
                        else:                            
                            try:
                                billing_address = models.OrganisationAddress.objects.create(organisation=org_obj,
                                                  line1=ledgergw_utils.remove_html_tags(billing_address['billing_line1']),
                                                  locality=ledgergw_utils.remove_html_tags(billing_address['billing_locality']),
                                                  state=ledgergw_utils.remove_html_tags(billing_address['billing_state']),
                                                  postcode=ledgergw_utils.remove_html_tags(billing_address['billing_postcode']),
                                                  country=ledgergw_utils.remove_html_tags(billing_address['billing_country']),
                                                 )    
                                org_obj.billing_address = billing_address                            

                            except Exception as e:
                                print ("ERROR: Saving Organisation billing Address")
                                print (e)
                                jsondata['status'] = 500
                                jsondata['message'] = 'error saving organisation billing details'
                                jsondata['data'] = {"message": "error saving organisation billing details"}



                    try:
                        org_obj.save()
                    except Exception as e:
                        print ("ERROR: Saving Organisation")
                        print (e)                    

                        jsondata['status'] = 500
                        jsondata['message'] = 'error saving organisation details'
                        jsondata['data'] = {"message": "error saving organisation details"}

                    jsondata['status'] = 200
                    jsondata['message'] = 'Success'
                    jsondata['data'] = {'organisation_id': organisation_id}
            else:
                    jsondata['status'] = 404
                    jsondata['message'] = 'Not found'
                    jsondata['data'] = {"message": "Not found"}

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        jsondata['status'] = 403
        jsondata['message'] = 'Key Issue'
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response

@csrf_exempt
def get_organisation(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            data = json.loads(request.POST.get('data', "{}"))
            organisation_id = data['organisation_id']          
            if models.Organisation.objects.filter(id=organisation_id).count() > 0:
                    org_obj = models.Organisation.objects.get(id=organisation_id)                                  
                    
                    jsondata['status'] = 200
                    jsondata['message'] = 'Success'
                    jsondata['data'] = {
                            "organisation_id": org_obj.id, 
                            "organisation_name": org_obj.name, 
                            "organisation_trading_name": org_obj.trading_name, 
                            "organisation_abn": org_obj.abn, 
                            "organisation_email": org_obj.email,
                            "billing_address": {
                                                "line1" : "",
                                                "locality": "",
                                                "state" : "",
                                                "postcode" : "",
                                                "country" : "AU"
                            },
                            "postal_address" : {
                                                "line1" : "",
                                                "locality": "",
                                                "state" : "",
                                                "postcode" : "",
                                                "country" : "AU"
                            }
                            }
                    
                    if org_obj.billing_address:
                        jsondata['data']['billing_address'] =   {"line1" : org_obj.billing_address.line1,
                                                                   "locality": org_obj.billing_address.locality,
                                                                   "state" : org_obj.billing_address.state,
                                                                   "postcode" : org_obj.billing_address.postcode,
                                                                   "country" : str(org_obj.billing_address.country)
                                                                }
                    if org_obj.postal_address:
                            jsondata['data']['postal_address'] = {"line1" : org_obj.postal_address.line1,
                                                                   "locality": org_obj.postal_address.locality,
                                                                   "state" : org_obj.postal_address.state,
                                                                   "postcode" : org_obj.postal_address.postcode,
                                                                   "country" : str(org_obj.postal_address.country)
                                                                  }

                    

            else:
                    jsondata['status'] = 404
                    jsondata['message'] = 'Not found '
                    jsondata['data'] = {}
                    jsondata['post'] = request.POST

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response   

@csrf_exempt
def get_all_organisation(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            org_array = []
            data = json.loads(request.POST.get('data', "{}"))           
            org_obj = models.Organisation.objects.all()
            for o in org_obj:
                org_row = {'organisation_id': o.id, "organisation_name": o.name, "organisation_abn": o.abn, "organisation_email": o.email}
                org_array.append(org_row)

            jsondata['status'] = 200
            jsondata['message'] = 'Success'
            jsondata['data'] = org_array
            
        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response       

@csrf_exempt
def get_search_organisation(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
      
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            ois_obj = {}
            org_array = []
            data = json.loads(request.POST.get('data', "{}"))
            organisation_name = data['organisation_name']
            organisation_abn = data['organisation_abn']
            search_filter = Q()
            if organisation_name:
                search_filter = Q(name__icontains=organisation_name)
            if organisation_abn:
                search_filter = Q(abn__icontains=organisation_abn)                            
            org_obj = models.Organisation.objects.filter(search_filter)
            
            if org_obj.count() > 0:
                    for o in org_obj:
                        org_row = {'organisation_id': o.id, "organisation_name": o.name, "organisation_abn": o.abn, "organisation_email": o.email}
                        org_array.append(org_row)

                    jsondata['status'] = 200
                    jsondata['message'] = 'Success'
                    jsondata['data'] = org_array

            else:
                    jsondata['status'] = 404
                    jsondata['message'] = 'Not found '
                    jsondata['data'] = {}
                    #jsondata['post'] = request.POST

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response   

def QueuePayemntAuditReportJob(request, *args, **kwargs):
        json_obj = {"data": {}}
        try:
           if helpers.is_payment_admin(request.user) is True:
                system_id = request.GET.get('system', "")
                job_date = request.GET.get('job_date', "")
                job_type = request.GET.get('job_type', "")
                job_cmd = ""
                job_date = re.sub("[^0-9]", "", job_date)
                parameters_json=[]
                if job_type == 'audit_report': 
                    job_cmd = "bpoint_ledger_payment_audit_report_segregated"
                    parameters_json=[str(job_date),str(system_id),]
                if job_type == 'timed_audit_report': 
                    job_cmd = "bpoint_ledger_time_seperated_report_segregated"
                    parameters_json=[str(job_date),str(system_id),]
                if job_type == 'unpaid_invoice_report': 
                    job_cmd = "unpaid_invoice_report"
                    parameters_json=[str(system_id),]                    
                
                ledgergw_models.JobQueue.objects.create(
                    job_cmd=job_cmd,
                    status=0,
                    parameters_json=json.dumps(parameters_json),
                    user=request.user
                )
                # job_queue = ledgergw_models.JobQueue.objects.filter(status=0)
                # for jq in job_queue:
                #     print (jq)
                #     jq.status = 1
                #     jq.save()
                

                json_obj['data'] = {'status': 200, "message" : "completed"} 
                return HttpResponse(json.dumps(json_obj), content_type='application/json')
           else:
                raise serializers.ValidationError('Permission Denied.')

        except Exception as e:
           print ("ERROR Making Oracle Refund Move")
           print (traceback.print_exc())
           raise


@csrf_exempt
def update_ledger_oracle_invoice(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    print ('update_ledger_oracle_invoice')
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
        
            ois_obj = {}
            org_array = []
            data = json.loads(request.POST.get('data', "{}"))
            #print (data)
            ledger_invoice_number = request.POST.get('ledger_invoice_number',None)
            oracle_invoice_number = request.POST.get('oracle_invoice_number',None)
            extension = request.POST.get('extension',None)
            
            oracle_invoice_file_base64 = request.POST.get('oracle_invoice_file_base64',None)

            oifilebase64 = oracle_invoice_file_base64
            ledger_invoice_number_obj = Invoice.objects.get(reference=ledger_invoice_number)

            if ledger_invoice_number:
                randomfile_name = get_random_string(length=15, allowed_chars=u'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')                
                b64data = oifilebase64.split(",")               
                cfile = ContentFile(base64.b64decode(b64data[1]), name=randomfile_name+'.'+extension)
                oi_document = OracleInvoiceDocument.objects.create(upload=cfile,name=randomfile_name,extension=extension)

                ledger_invoice_number_obj.oracle_invoice_file=oi_document
                ledger_invoice_number_obj.oracle_invoice_number=oracle_invoice_number
                ledger_invoice_number_obj.save()
                
                jsondata['status'] = 200
                jsondata['message'] = 'Success'
                jsondata['data'] = org_array
                
            else:
                jsondata['status'] = 404
                jsondata['message'] = 'Not found '
                jsondata['data'] = {}
                #jsondata['post'] = request.POST

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response   

@csrf_exempt
def check_oracle_code(request,apikey):
    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    ledger_user_json  = {}
    print ('update_ledger_oracle_invoice')
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            try:
                oracle_code = request.POST.get('oracle_code','')
                print (oracle_code)
                if payment_models.OracleAccountCode.objects.filter(active_receivables_activities=oracle_code).count() > 0:
                        json_obj = {'found': True, 'code': oracle_code}
                else:
                        json_obj = {'found': False, 'code': oracle_code}

                jsondata['status'] = 200
                jsondata['message'] = 'Success'
                jsondata['data'] = json_obj                
            except Exception as e:
                print ("CheckOracleCodeView 1.4")
                print(traceback.print_exc())
                jsondata['status'] = 500
                jsondata['message'] = 'Error: {}'.format(str(e))
                jsondata['data'] = {}  

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    else:
        pass
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response   


@csrf_exempt
def send_save_payment_method_link(request,apikey):

    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    data = json.loads(request.POST.get('data', "{}"))
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            try:
                
                # get submitted email and system url link to add card
                email = request.POST.get('email', None)
                system_url = request.POST.get('PAYMENT_INTERFACE_SYSTEM_URL', None)
                system_id = request.POST.get('PAYMENT_INTERFACE_SYSTEM_ID', None)
                logger.info(f"Request to send save payment method link to {email} for system {system_id} - {system_url}")
                try:
                    system = payment_models.OracleInterfaceSystem.objects.get(id=system_id)
                except:
                    logger.error(f"Oracle interface system with provided PAYMENT_INTERFACE_SYSTEM_ID {system_id} does not exist.")
                    raise ValidationError(f"Oracle interface system with provided PAYMENT_INTERFACE_SYSTEM_ID {system_id} does not exist.")
                                    
                try:
                    user = models.EmailUser.objects.filter(email__iexact=email.lower()).first()
                except:
                    logger.error("Email Address does not exist in the system.")
                    raise ValidationError("Email Address does not exist in the system.")

                #NOTE: this may be a temporary solution to ensure sending emails is rate limited
                cache_key = f"add_payment_method_link:{email}"
                if cache.get(cache_key):
                    jsondata['status'] = 429
                    jsondata['message'] = f'Too many requests. Email can be sent again from {cache.get(cache_key).strftime("%d %B %Y %I:%M:%S %p")}.'
                    jsondata['data'] = {}  
                    logger.error(jsondata['message'])
                    return HttpResponse(json.dumps(jsondata), content_type='application/json')
                cache.set(cache_key, datetime.now()+timedelta(seconds=settings.SEND_EMAIL_RATE_LIMIT), timeout=settings.SEND_EMAIL_RATE_LIMIT)
                # generate temporary auth token
                logger.info(f"Setting auth token with email {email}")
                token = signing.dumps(
                    {
                        "email": email,
                    },
                    salt="add-payment-method-token"
                )

                url = system_url + "/ledger-ui/temp-add-payment-method/?token=" + token
                try:
                    logger.info(f"Sending email with url {url}")
                    expiry_time = (datetime.now() + timedelta(seconds=settings.ADD_METHOD_TOKEN_EXPIRY_TIME)).strftime("%d %B %Y %I:%M:%S %p")
                    send_save_payment_method_link_email(email, url, user, system, expiry_time)
                except Exception as e:
                    print(e)
                    cache.delete(cache_key)
                    raise ValidationError("Failed to send save payment method link email.")

                jsondata['status'] = 200
                jsondata['message'] = 'Success'
            except Exception as e:
                print(traceback.print_exc())
                jsondata['status'] = 500
                jsondata['message'] = 'Error: {}'.format(str(e))
                jsondata['data'] = {}  

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response   

@csrf_exempt
def send_payment_link(request,apikey):

    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    data = json.loads(request.POST.get('data', "{}"))
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            try:
                
                # get submitted email and system url link to add card
                email = request.POST.get('email', None)
                system_url = request.POST.get('PAYMENT_INTERFACE_SYSTEM_URL', None)
                system_id = request.POST.get('PAYMENT_INTERFACE_SYSTEM_ID', None)
                basket_id = request.POST.get('basket_id', None)
                logger.info(f"Request to send payment link to {email} for system {system_id} - {system_url}")
                try:
                    system = payment_models.OracleInterfaceSystem.objects.get(id=system_id)
                except:
                    logger.error(f"Oracle interface system with provided PAYMENT_INTERFACE_SYSTEM_ID {system_id} does not exist.")
                    raise ValidationError(f"Oracle interface system with provided PAYMENT_INTERFACE_SYSTEM_ID {system_id} does not exist.")
                                    
                try:
                    user = models.EmailUser.objects.filter(email__iexact=email.lower()).first()
                except:
                    logger.error("Email Address does not exist in the system.")
                    raise ValidationError("Email Address does not exist in the system.")

                #NOTE: this may be a temporary solution to ensure sending emails is rate limited
                cache_key = f"payment_link:{email}"
                if cache.get(cache_key):
                    jsondata['status'] = 429
                    jsondata['message'] = f'Too many requests. Email can be sent again from {cache.get(cache_key).strftime("%d %B %Y %I:%M:%S %p")}.'
                    jsondata['data'] = {}  
                    return HttpResponse(json.dumps(jsondata), content_type='application/json')
                cache.set(cache_key, datetime.now()+timedelta(seconds=settings.SEND_EMAIL_RATE_LIMIT), timeout=settings.SEND_EMAIL_RATE_LIMIT)

                try:
                    basket = basket_models.Basket.objects.get(id=int(basket_id))
                    if not basket.status in (basket_models.Basket.OPEN, basket_models.Basket.FROZEN, basket_models.Basket.SAVED):
                        jsondata['status'] = 409
                        jsondata['message'] = f"Basket status is {basket.status}; payment can no longer be taken - it may have already been paid."
                        jsondata['data'] = {}  
                        return HttpResponse(json.dumps(jsondata), content_type='application/json')
                except:
                    print("No basket to validate with")


                if settings.SEND_DIRECT_BPOINT_LINK: #NOTE this is set to False by default
                    try:
                        basket = basket_models.Basket.objects.get(id=int(basket_id))
                        order = order_models.Order.objects.get(basket=basket, user=user)
                        invoice = Invoice.objects.get(order_number=order.number)
                        from ledger.payments.pdf import create_invoice_pdf_bytes
                        invoice_pdf = create_invoice_pdf_bytes('invoice.pdf',invoice)
                        attachment = ('invoice#{}.pdf'.format(invoice.reference), invoice_pdf, 'application/pdf')
                    except:
                        attachment = None
                    url = get_hpp_payment_link(request, basket_id, system_url)
                    send_payment_link_email(email, url, user, system, None, attachment)
                    #instead of a token authenticated view of the payment details prior to payment, send a link to go directly to BPoint
                else:
                    CheckoutSessionData = get_class('checkout.utils', 'CheckoutSessionData')
                    checkout_session = CheckoutSessionData(request)

                    #NOTE here we provide session variables required for the recipient to re-create the same session on their end
                    # we do not include any privileged or overriding values via this session, only those session variables required 
                    #(mainly invoice details and the notification url)
                    # we also override the return url to use a ledger api client interface to ensure the user does not need to be logged in

                    # everything include here should be provided with the understanding that:
                    #   the recipient will be able to read these values
                    #   the recipient will not be able to change these values

                    future_invoice = False
                    invoice_reference = None
                    try:
                        basket = basket_models.Basket.objects.get(id=int(basket_id))
                        order = order_models.Order.objects.get(basket=basket, user=user)
                        invoice = Invoice.objects.get(order_number=order.number)
                        from ledger.payments.pdf import create_invoice_pdf_bytes
                        invoice_pdf = create_invoice_pdf_bytes('invoice.pdf',invoice)
                        invoice_reference = invoice.reference
                        future_invoice = True
                        attachment = ('invoice#{}.pdf'.format(invoice.reference), invoice_pdf, 'application/pdf')
                    except:
                        attachment = None

                    logger.info("Setting auth token with values:\n" +
                        "\nemail: " + str(email) +
                        "\nbasket_id: " + str(basket_id) +
                        "\nledger_id: " + str(user.id) +
                        "\nsystem: " + str(checkout_session.system()) +
                        "\nreturn_url: " + str(checkout_session.return_url()) +
                        "\nreturn_preload_url: " + str(checkout_session.return_preload_url()) +
                        "\ninvoice_text: " + str(checkout_session.get_invoice_text()) +
                        "\nbasket_owner: " + str(checkout_session.basket_owner()) +
                        "\nsession_type: " + str(checkout_session.get_session_type()) +
                        "\nfuture_invoice: " + str(future_invoice) +
                        "\ninvoice_reference: " + str(invoice_reference))
                    # generate temporary auth token
                    token = signing.dumps(
                        {
                            "email": email,
                            "basket_id": basket_id,
                            "ledger_id": user.id,
                            "system": checkout_session.system(),
                            "return_url": checkout_session.return_url(),
                            "return_preload_url": checkout_session.return_preload_url(),
                            "invoice_text": checkout_session.get_invoice_text(),
                            "basket_owner": checkout_session.basket_owner(),
                            "session_type": checkout_session.get_session_type(),
                            "future_invoice": future_invoice,
                            "invoice_reference": invoice_reference,
                        },
                        salt="payment-token"
                    )  

                    url = system_url + "/ledger-api/create-token-session/?token=" + token
                    try:
                        expiry_time = (datetime.now() + timedelta(seconds=settings.PAYMENT_TOKEN_EXPIRY_TIME)).strftime("%d %B %Y %I:%M:%S %p")
                        logger.info(f"Sending email with url {url}")
                        send_payment_link_email(email, url, user, system, expiry_time, attachment)
                    except Exception as e:
                        print(e)
                        cache.delete(cache_key)
                        raise ValidationError("Failed to send payment link email.")

                jsondata['status'] = 200
                jsondata['message'] = 'Success'
            except Exception as e:
                print(traceback.print_exc())
                jsondata['status'] = 500
                jsondata['message'] = 'Error: {}'.format(str(e))
                jsondata['data'] = {}  

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response   

def validate_save_payment_method_link_token(request, apikey):

    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    data = json.loads(request.POST.get('data', "{}"))
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            try:
                token = request.GET.get("token", None)
                try:
                    data = signing.loads(
                        token,
                        salt="add-payment-method-token",
                        max_age=settings.ADD_METHOD_TOKEN_EXPIRY_TIME,
                    )

                    email = data["email"]

                    user = models.EmailUser.objects.filter(email__iexact=email.lower()).first()

                    if user:
                        jsondata['data'] = {
                            'email': email,
                            'ledger_id': user.id,
                        }  
                        jsondata['message'] = "Token valid for email user account."
                        jsondata['status'] = 200
                    else:
                        user = None
                        print("Invalid token")
                        jsondata['status'] = 400
                        jsondata['message'] = 'User account for email provided by token does not exist in the system'
                        jsondata['data'] = {}  

                except:
                    print("Invalid token")
                    jsondata['status'] = 400
                    jsondata['message'] = 'Invalid or expired token'
                    jsondata['data'] = {}  
            except Exception as e:
                print(traceback.print_exc())
                jsondata['status'] = 500
                jsondata['message'] = 'Error: {}'.format(str(e))
                jsondata['data'] = {}

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'
    
    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response  

def validate_payment_link_token(request, apikey):

    jsondata = {'status': 404, 'message': 'API Key Not Found'}
    data = json.loads(request.POST.get('data', "{}"))
    if ledgerapi_models.API.objects.filter(api_key=apikey,active=1).count():
        if ledgerapi_utils.api_allow(ledgerapi_utils.get_client_ip(request),apikey) is True:
            try:
                token = request.GET.get("token", None)
                try:
                    data = signing.loads(
                        token,
                        salt="payment-token",
                        max_age=settings.PAYMENT_TOKEN_EXPIRY_TIME,
                    )

                    email = data["email"]
                    basket_id = data["basket_id"]

                    basket_hash = BasketMiddleware(None).get_basket_hash(basket_id)
                    
                    user = models.EmailUser.objects.filter(email__iexact=email.lower()).first()

                    if user:
                        jsondata['data'] = {
                            'basket_id': basket_id,
                            'ledger_id': user.id,
                            'system': data['system'] if 'system' in data else None,
                            'return_url': data['return_url'] if 'return_url' in data else None,
                            'return_preload_url': data['return_preload_url'] if 'return_preload_url' in data else None,
                            'invoice_text': data['invoice_text'] if 'invoice_text' in data else None,
                            'basket_owner': data['basket_owner'] if 'basket_owner' in data else None,
                            'session_type': data['session_type'] if 'session_type' in data else None,
                            'basket_hash': basket_hash,
                            "future_invoice": data['future_invoice'] if 'future_invoice' in data else None,
                            "invoice_reference": data['invoice_reference'] if 'invoice_reference' in data else None,
                        }  
                        jsondata['message'] = "Token valid for email user account."
                        jsondata['status'] = 200
                    else:
                        user = None
                        print("Invalid token")
                        jsondata['status'] = 400
                        jsondata['message'] = 'User account for email provided by token does not exist in the system'
                        jsondata['data'] = {}
                except:
                    print("Invalid token")
                    jsondata['status'] = 400
                    jsondata['message'] = 'Invalid or expired token'
                    jsondata['data'] = {}  
            except Exception as e:
                print(traceback.print_exc())
                jsondata['status'] = 500
                jsondata['message'] = 'Error: {}'.format(str(e))
                jsondata['data'] = {}

        else:
            jsondata['status'] = 403
            jsondata['message'] = 'Access Forbidden'

    response = HttpResponse(json.dumps(jsondata), content_type='application/json')
    return response  